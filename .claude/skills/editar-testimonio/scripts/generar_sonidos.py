#!/usr/bin/env python3
"""Genera efectos de sonido propios (sin derechos de terceros) para reels.

Uso: python3 generar_sonidos.py CARPETA_SALIDA
Crea: whoosh.wav (zoom/transicion), pop.wav (texto que aparece), click.wav (palabra destacada),
      ding.wav (momento positivo), boom.wav (golpe en frase fuerte), riser.wav (tension antes de algo)
"""
import sys, os, wave
import numpy as np

SR = 48000


def guardar(nombre, x, carpeta):
    x = x / (np.abs(x).max() + 1e-9) * 0.9
    est = np.stack([x, x], 1)
    with wave.open(os.path.join(carpeta, nombre), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((est * 32767).astype(np.int16).tobytes())


def env(n, ataque, caida):
    t = np.linspace(0, 1, n)
    a = np.minimum(1, t / max(ataque, 1e-4))
    return a * np.exp(-t * caida)


def filtro_paso_banda(x, centro, ancho=0.5):
    # filtro de una sola pasada en frecuencia (simple y suficiente para efectos)
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.exp(-((np.log2(f + 1) - np.log2(centro)) ** 2) / (2 * ancho ** 2))
    return np.fft.irfft(X * g, len(x))


def whoosh():
    n = int(SR * 0.55); t = np.arange(n) / SR
    ruido = np.random.default_rng(1).standard_normal(n)
    # barrido: se filtra en ventanas con centro que sube y baja
    out = np.zeros(n); win = 2048
    for i in range(0, n - win, win // 2):
        c = 300 + 2600 * np.sin(np.pi * i / n) ** 2
        out[i:i + win] += filtro_paso_banda(ruido[i:i + win] * np.hanning(win), c, 0.6)
    return out * np.sin(np.pi * t / t[-1]) ** 1.5


def pop():
    n = int(SR * 0.12); t = np.arange(n) / SR
    f = 900 * np.exp(-t * 25) + 350
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.01, 30)


def click():
    n = int(SR * 0.05); t = np.arange(n) / SR
    return (np.sin(2 * np.pi * 2400 * t) + 0.5 * np.random.default_rng(2).standard_normal(n) * np.exp(-t * 400)) * env(n, 0.002, 60)


def ding():
    n = int(SR * 1.2); t = np.arange(n) / SR
    x = sum(a * np.sin(2 * np.pi * 1318.5 * k * t) for k, a in [(1, 1), (2.01, 0.35), (3.02, 0.15)])
    return x * env(n, 0.003, 5)


def boom():
    n = int(SR * 0.9); t = np.arange(n) / SR
    f = 110 * np.exp(-t * 6) + 42
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.005, 5)
    x += 0.3 * filtro_paso_banda(np.random.default_rng(3).standard_normal(n), 200, 0.8) * env(n, 0.002, 25)
    return x


def riser():
    n = int(SR * 1.5); t = np.arange(n) / SR
    f = 200 * (2 ** (t / t[-1] * 3))
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.4
    x += 0.6 * filtro_paso_banda(np.random.default_rng(4).standard_normal(n), 2500, 1.2)
    return x * (t / t[-1]) ** 2


if __name__ == "__main__":
    carpeta = sys.argv[1]; os.makedirs(carpeta, exist_ok=True)
    for nombre, fn in [("whoosh", whoosh), ("pop", pop), ("click", click), ("ding", ding), ("boom", boom), ("riser", riser)]:
        guardar(nombre + ".wav", fn(), carpeta)
        print(nombre)
