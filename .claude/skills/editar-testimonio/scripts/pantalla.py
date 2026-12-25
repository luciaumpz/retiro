#!/usr/bin/env python3
"""Pega un video dentro de la pantalla de una foto (compu, celular, tele), con perspectiva.

Uso:
  python3 pantalla.py FOTO VIDEO --esquinas "x,y x,y x,y x,y" --salida mockup.mp4 [--ancho 1080]

Las esquinas van en pixeles de la FOTO ORIGINAL, en este orden:
arriba-izquierda, arriba-derecha, abajo-derecha, abajo-izquierda.
Si no se pasan, se intenta detectar la pantalla sola (la zona clara mas grande rodeada de marco oscuro)
y se imprimen, para revisarlas.

Requiere: pip install opencv-python-headless
"""
import argparse, json, subprocess, sys

import cv2
import numpy as np


def detectar(foto):
    g = cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY)
    m = (g > 110).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    cnt, _ = cv2.findContours((lab == i).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cnt, key=cv2.contourArea)
    ap = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True).reshape(-1, 2)
    if len(ap) != 4:
        sys.exit("No pude detectar 4 esquinas: pasalas con --esquinas")
    s, d = ap.sum(1), ap[:, 0] - ap[:, 1]
    return np.float32([ap[s.argmin()], ap[d.argmax()], ap[s.argmax()], ap[d.argmin()]])


def info(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate", "-of", "json", video],
                         capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    return s["width"], s["height"], s["r_frame_rate"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("foto")
    p.add_argument("video")
    p.add_argument("--esquinas", default=None)
    p.add_argument("--ancho", type=int, default=1080, help="ancho del video final (el alto sigue a la foto)")
    p.add_argument("--reflejo", type=float, default=0.0, help="cuanto del brillo original de la pantalla se mantiene (0-1)")
    p.add_argument("--salida", default="mockup.mp4")
    a = p.parse_args()

    foto = cv2.imread(a.foto)
    if a.esquinas:
        esq = np.float32([[float(v) for v in xy.split(",")] for xy in a.esquinas.split()])
    else:
        esq = detectar(foto)
        print("Esquinas detectadas:", " ".join(f"{int(x)},{int(y)}" for x, y in esq), file=sys.stderr)

    esc = a.ancho / foto.shape[1]
    W, H = a.ancho, int(round(foto.shape[0] * esc / 2)) * 2
    foto = cv2.resize(foto, (W, H), interpolation=cv2.INTER_AREA)
    esq = esq * esc

    vw, vh, fps = info(a.video)
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [vw, 0], [vw, vh], [0, vh]]), esq)
    # mascara con bordes suaves (se dibuja al doble y se achica, para que no quede serrucho)
    mask = cv2.warpPerspective(np.full((vh * 2, vw * 2), 255, np.uint8),
                               cv2.getPerspectiveTransform(np.float32([[0, 0], [vw * 2, 0], [vw * 2, vh * 2], [0, vh * 2]]), esq),
                               (W, H), flags=cv2.INTER_AREA)
    alfa = (mask.astype(np.float32) / 255.0)[..., None]
    base = foto.astype(np.float32)

    lee = subprocess.Popen(["ffmpeg", "-v", "error", "-i", a.video, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           stdout=subprocess.PIPE)
    escribe = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                                "-s", f"{W}x{H}", "-r", fps, "-i", "-", "-i", a.video,
                                "-map", "0:v", "-map", "1:a?", "-map_chapters", "-1", "-map_metadata", "-1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1", "-preset", "medium", "-crf", "19",
                                "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", a.salida],
                               stdin=subprocess.PIPE)
    tam = vw * vh * 3
    while True:
        buf = lee.stdout.read(tam)
        if len(buf) < tam:
            break
        cuadro = np.frombuffer(buf, np.uint8).reshape(vh, vw, 3)
        pegado = cv2.warpPerspective(cuadro, M, (W, H), flags=cv2.INTER_LINEAR).astype(np.float32)
        pantalla = pegado * (1 - a.reflejo) + base * a.reflejo
        out = base * (1 - alfa) + pantalla * alfa
        escribe.stdin.write(out.clip(0, 255).astype(np.uint8).tobytes())
    escribe.stdin.close()
    lee.wait()
    if escribe.wait() != 0:
        sys.exit("Fallo la codificacion")
    print(a.salida)


if __name__ == "__main__":
    main()
