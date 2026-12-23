#!/usr/bin/env python3
"""Retoque de rostro leve: suaviza la piel de la cara sin tocar ojos, cejas, boca ni pelo.

Uso:
  python3 retoque.py ENTRADA.mp4 --salida SALIDA.mp4 [--fuerza 0.5] [--luz 0.03] [--desde S --hasta S]
  python3 retoque.py ENTRADA.mp4 --cuadro 12.5 --salida comparacion.png   # antes/despues de un cuadro

--fuerza  0 = nada, 1 = suavizado completo. 0.4-0.6 es "leve, natural".
--luz     ilumina un poco solo la cara (0 = nada, 0.03 = leve).

Requiere: pip install mediapipe opencv-python-headless
y el modelo modelos/face_landmarker.task (de storage.googleapis.com/mediapipe-models/...).
"""
import argparse, json, os, subprocess, sys

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision

MODELO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "modelos", "face_landmarker.task")
C = vision.FaceLandmarksConnections


def indices(conexiones):
    return sorted({i for c in conexiones for i in (c.start, c.end)})


OVALO = C.FACE_LANDMARKS_FACE_OVAL
PROTEGER = [C.FACE_LANDMARKS_LEFT_EYE, C.FACE_LANDMARKS_RIGHT_EYE, C.FACE_LANDMARKS_LEFT_EYEBROW,
            C.FACE_LANDMARKS_RIGHT_EYEBROW, C.FACE_LANDMARKS_LIPS]


def poligono(puntos, conexiones):
    """Ordena los puntos de un contorno siguiendo sus conexiones."""
    sig = {}
    for c in conexiones:
        sig.setdefault(c.start, c.end)
    ini = conexiones[0].start
    orden, actual = [ini], sig.get(ini)
    while actual is not None and actual != ini and len(orden) < 200:
        orden.append(actual)
        actual = sig.get(actual)
    return np.int32([puntos[i] for i in orden])


def mascara(puntos, h, w):
    m = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(m, cv2.convexHull(poligono(puntos, OVALO)), 255)
    cara = int(np.ptp(puntos[:, 0]))
    for zona in PROTEGER:
        p = np.int32([puntos[i] for i in indices(zona)])
        cv2.fillConvexPoly(m, cv2.convexHull(p), 0)
        # un margen alrededor de ojos/cejas/boca para no ablandar los bordes
        cv2.drawContours(m, [cv2.convexHull(p)], -1, 0, max(2, cara // 40))
    k = max(3, (cara // 12) | 1)
    return cv2.GaussianBlur(m, (k, k), 0).astype(np.float32) / 255.0


def retocar(cuadro, det, ts_ms, fuerza, luz):
    h, w = cuadro.shape[:2]
    esc = 640 / max(h, w)
    chico = cv2.resize(cuadro, (int(w * esc), int(h * esc)), interpolation=cv2.INTER_AREA)
    img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(chico, cv2.COLOR_BGR2RGB))
    res = det.detect_for_video(img, ts_ms)
    if not res.face_landmarks:
        return cuadro
    out = cuadro.astype(np.float32)
    for lm in res.face_landmarks:
        pts = np.float32([[p.x * w, p.y * h] for p in lm])
        x0, y0 = np.maximum(pts.min(0) - 20, 0).astype(int)
        x1, y1 = np.minimum(pts.max(0) + 20, [w, h]).astype(int)
        zona = cuadro[y0:y1, x0:x1]
        cara = x1 - x0
        # suavizado que respeta bordes (piel lisa, rasgos nitidos)
        d = max(5, cara // 45)
        suave = cv2.bilateralFilter(zona, d, 28, d * 1.5).astype(np.float32)
        # devolver un poco de textura fina para que no quede "plastico"
        detalle = zona.astype(np.float32) - cv2.GaussianBlur(zona, (0, 0), 1.2).astype(np.float32)
        suave += detalle * 0.35
        if luz:
            suave = suave * (1 + luz) + 255 * luz * 0.3
        m = mascara(pts - [x0, y0], y1 - y0, x1 - x0)[..., None] * fuerza
        out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - m) + suave * m
    return out.clip(0, 255).astype(np.uint8)


def detector():
    op = vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=MODELO),
                                      running_mode=vision.RunningMode.VIDEO, num_faces=2)
    return vision.FaceLandmarker.create_from_options(op)


def info(video):
    s = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate", "-of", "json", video],
                                  capture_output=True, text=True, check=True).stdout)["streams"][0]
    return s["width"], s["height"], s["r_frame_rate"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--salida", required=True)
    p.add_argument("--fuerza", type=float, default=0.5)
    p.add_argument("--luz", type=float, default=0.03)
    p.add_argument("--cuadro", type=float, default=None, help="solo compara antes/despues en este segundo (PNG)")
    a = p.parse_args()
    det = detector()

    if a.cuadro is not None:
        cap = cv2.VideoCapture(a.video)
        cap.set(cv2.CAP_PROP_POS_MSEC, a.cuadro * 1000)
        ok, c = cap.read()
        if not ok:
            sys.exit("No pude leer ese cuadro")
        r = retocar(c, det, 0, a.fuerza, a.luz)
        cv2.imwrite(a.salida, np.hstack([c, r]))
        print(a.salida)
        return

    w, h, fps = info(a.video)
    num, den = (int(x) for x in fps.split("/"))
    lee = subprocess.Popen(["ffmpeg", "-v", "error", "-i", a.video, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           stdout=subprocess.PIPE)
    escribe = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
                                "-r", fps, "-i", "-", "-i", a.video, "-map", "0:v", "-map", "1:a?", "-map_chapters", "-1", "-map_metadata", "-1",
                                "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
                                "-c:a", "copy", "-movflags", "+faststart", a.salida], stdin=subprocess.PIPE)
    tam, i = w * h * 3, 0
    while True:
        buf = lee.stdout.read(tam)
        if len(buf) < tam:
            break
        c = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
        escribe.stdin.write(retocar(c, det, int(i * 1000 * den / num), a.fuerza, a.luz).tobytes())
        i += 1
        if i % 150 == 0:
            print(f"\r  {i} cuadros", end="", file=sys.stderr, flush=True)
    escribe.stdin.close()
    lee.wait()
    if escribe.wait() != 0:
        sys.exit("Fallo la codificacion")
    print(f"\n{a.salida}")


if __name__ == "__main__":
    main()
