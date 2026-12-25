#!/usr/bin/env python3
"""Mejora de imagen automatica: luz, contraste, color, nitidez y ruido.

Analiza el video (brillo medio, contraste, saturacion) y arma un ajuste a medida:
si esta oscuro lo levanta, si ya esta bien lo deja casi igual.

Uso:
  python3 mejorar.py ENTRADA.mp4 --salida SALIDA.mp4 [--intensidad 1.0]
  python3 mejorar.py ENTRADA.mp4 --cuadro 3 --salida comparacion.png   # antes/despues de un cuadro
  python3 mejorar.py ENTRADA.mp4 --solo-filtro                          # imprime el filtro de ffmpeg

--intensidad  0.5 = mas sutil, 1 = normal, 1.5 = mas marcado.
"""
import argparse, json, subprocess, sys

import numpy as np


def medir(video, muestras=12):
    """Mide brillo (0-1), contraste y saturacion promedio sobre varios cuadros."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                               capture_output=True, text=True, check=True).stdout)
    import cv2
    vals = []
    for k in range(muestras):
        t = dur * (k + 0.5) / muestras
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1",
                              "-vf", "scale=320:-2", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                             capture_output=True).stdout
        if not raw:
            continue
        n = len(raw) // 3
        w = 320
        img = np.frombuffer(raw, np.uint8).reshape(n // w, w, 3)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32) / 255
        y = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
        vals.append((y.mean(), np.percentile(y, 95) - np.percentile(y, 5), hsv[..., 1].mean()))
    b, c, s = np.mean(vals, 0)
    return float(b), float(c), float(s)


def filtro(video, intensidad=1.0):
    b, c, s = medir(video)
    k = intensidad
    # luz: llevar el brillo medio hacia ~0.52 con gamma (levanta medios tonos sin quemar blancos)
    objetivo = 0.52
    # siempre un poco mas de luz en los medios tonos (cara), y mas si el video esta oscuro.
    # El brillo medio engania con paredes blancas, por eso hay un minimo fijo.
    gamma = 1 + 0.10 * k
    if b < objetivo:
        gamma += min(0.40, (objetivo - b) * 1.6) * k
    elif b > 0.70:
        gamma -= min(0.10, (b - 0.70) * 0.8) * k
    # contraste: si el rango es chato, un poco mas
    contraste = 1 + (0.10 if c < 0.6 else 0.05) * k
    # color: vida sin pasarse (videos ya saturados casi no se tocan)
    saturacion = 1 + max(0.0, 0.14 - s * 0.25) * k
    # ruido: mas limpieza cuanto mas oscuro el original
    ruido = 1.5 + max(0, 0.45 - b) * 6
    f = (f"hqdn3d={ruido:.2f}:{ruido:.2f}:3:3,"
         f"eq=gamma={gamma:.3f}:contrast={contraste:.3f}:saturation={saturacion:.3f},"
         f"unsharp=5:5:{0.45 * k:.2f}:5:5:0")
    info = f"brillo {b:.2f}, contraste {c:.2f}, saturacion {s:.2f} -> gamma {gamma:.2f}, contraste {contraste:.2f}, saturacion {saturacion:.2f}"
    return f, info


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--salida")
    p.add_argument("--intensidad", type=float, default=1.0)
    p.add_argument("--cuadro", type=float, default=None)
    p.add_argument("--solo-filtro", action="store_true")
    a = p.parse_args()
    f, info = filtro(a.video, a.intensidad)
    print(info, file=sys.stderr)
    if a.solo_filtro:
        print(f)
        return
    if a.cuadro is not None:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(a.cuadro), "-i", a.video, "-frames:v", "1",
                        "-filter_complex", f"[0:v]split[a][b];[b]{f}[m];[a][m]hstack", a.salida], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-stats", "-i", a.video, "-vf", f, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
                        "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "copy",
                        "-movflags", "+faststart", a.salida], check=True)
    print(a.salida)


if __name__ == "__main__":
    main()
