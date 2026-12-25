#!/usr/bin/env python3
"""Musica navidenia ORIGINAL (compuesta y sintetizada aca, sin derechos de terceros):
campanitas con la melodia, piano en arpegios, bajo suave, colchon de cuerdas y cascabeles.

Uso:
  python3 musica_navidad.py --duracion 80 --bpm 96 --salida musica.wav

La musica dura `duracion` segundos y termina con un acorde final que se apaga.
Los compases duran 4 tiempos: a 96 bpm un tiempo = 0.625 s (para cortar el video en el pulso).
"""
import argparse, wave

import numpy as np

SR = 48000
NOTAS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def f(nota):
    """'E5' -> Hz"""
    n = NOTAS[nota[0]] + (1 if "#" in nota else 0) + 12 * (int(nota[-1]) + 1)
    return 440.0 * 2 ** ((n - 69) / 12)


def env(n, ataque, caida):
    t = np.arange(n) / SR
    e = np.exp(-t / caida)
    a = int(ataque * SR)
    if a:
        e[:a] *= np.linspace(0, 1, a)
    return e


def campana(hz, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for r, a, c in [(1, 1.0, 1.6), (2.0, 0.35, 0.9), (3.01, 0.18, 0.5), (4.2, 0.08, 0.3), (5.43, 0.05, 0.2)]:
        s += a * np.sin(2 * np.pi * hz * r * t) * np.exp(-t / c)
    return s * env(n, 0.003, 10)


def piano(hz, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = sum((0.9 ** k / k) * np.sin(2 * np.pi * hz * k * t * (1 + 0.0004 * k)) * np.exp(-t * k / 1.4)
            for k in range(1, 7))
    return s * env(n, 0.006, 1.6)


def bajo(hz, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    return (np.sin(2 * np.pi * hz * t) + 0.25 * np.sin(4 * np.pi * hz * t)) * env(n, 0.01, 0.9)


def colchon(hzs, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for hz in hzs:
        for d in (-0.15, 0.15):
            for k, a in ((1, 1), (2, 0.3), (3, 0.12)):
                s += a * np.sin(2 * np.pi * (hz + d) * k * t)
    a = min(n, int(0.6 * SR))
    e = np.ones(n)
    e[:a] = np.linspace(0, 1, a)
    e[-a:] *= np.linspace(1, 0, a)
    return s * e / (len(hzs) * 2)


def cascabel(dur, rng):
    n = int(dur * SR)
    ruido = rng.standard_normal(n)
    ruido = np.diff(ruido, prepend=0)  # agudo
    ruido = np.diff(ruido, prepend=0)
    t = np.arange(n) / SR
    return ruido * np.exp(-t / 0.035) * 0.15


ACORDES = {"C": ["C3", "E4", "G4", "C5"], "Am": ["A2", "C4", "E4", "A4"], "F": ["F2", "A3", "C4", "F4"],
           "G": ["G2", "B3", "D4", "G4"], "Em": ["E2", "B3", "E4", "G4"], "Dm": ["D3", "A3", "D4", "F4"]}
# 16 compases: (acorde, melodia en tiempos; "-" alarga la nota anterior, "." silencio)
PARTE = [
    ("C", "E5 G5 C6 B5"), ("Am", "A5 - G5 E5"), ("F", "F5 A5 C6 A5"), ("G", "G5 - - D5"),
    ("C", "E5 G5 C6 D6"), ("Em", "B5 - G5 E5"), ("F", "A5 G5 F5 A5"), ("G", "G5 - - ."),
    ("Am", "C6 B5 A5 E5"), ("F", "F5 A5 C6 -"), ("C", "E6 D6 C6 G5"), ("G", "D6 - B5 G5"),
    ("Am", "A5 C6 E6 D6"), ("F", "C6 A5 F5 A5"), ("G", "G5 B5 D6 B5"), ("C", "C6 - - ."),
]


def componer(duracion, bpm):
    beat = 60.0 / bpm
    compas = 4 * beat
    total = int((duracion + 4) * SR)
    L, R = np.zeros(total), np.zeros(total)
    rng = np.random.default_rng(7)

    def poner(s, t, vol, pan=0.0):
        i = int(t * SR)
        if i >= total:
            return
        s = s[: total - i] * vol
        L[i:i + len(s)] += s * (1 - pan) / 1.4
        R[i:i + len(s)] += s * (1 + pan) / 1.4

    n_comp = int((duracion - 2.5) // compas)
    for c in range(n_comp):
        t0 = c * compas
        acorde, mel = PARTE[c % len(PARTE)]
        notas = ACORDES[acorde]
        intro = c < 2  # los primeros compases: solo piano y campanitas suaves
        poner(colchon([f(x) for x in notas[1:]], compas + 0.4), t0, 0.05 if not intro else 0.03)
        if not intro:
            poner(bajo(f(notas[0]) , compas), t0, 0.22)
            poner(bajo(f(notas[0]), beat * 2), t0 + 2 * beat, 0.12)
        # arpegio de piano en corcheas
        arp = notas[1:] + [notas[2]]
        for k in range(8):
            hz = f(arp[k % 4]) * (2 if k >= 4 else 1)
            poner(piano(hz, 1.6), t0 + k * beat / 2, 0.10 if not intro else 0.08, pan=-0.3 + 0.08 * (k % 4))
        # melodia en campanitas (desde el compas 2)
        if c >= 1:
            ts = mel.split()
            for k, nota in enumerate(ts):
                if nota in "-.":
                    continue
                largo = 1
                while k + largo < len(ts) and ts[k + largo] == "-":
                    largo += 1
                poner(campana(f(nota), 2.5 + largo * beat), t0 + k * beat, 0.16, pan=0.2)
        # cascabeles en corcheas, con acento en los tiempos (desde el compas 3)
        if c >= 3 and c < n_comp - 1:
            for k in range(8):
                poner(cascabel(0.12, rng), t0 + k * beat / 2 + rng.uniform(0, 0.01), 0.10 if k % 2 == 0 else 0.06,
                      pan=0.4)
    # final: acorde de C largo con campanitas que bajan
    tf = n_comp * compas
    for i, nota in enumerate(["C6", "G5", "E5", "C5"]):
        poner(campana(f(nota), 4.0), tf + i * beat / 2, 0.14, pan=0.2 - 0.1 * i)
    poner(colchon([f(x) for x in ["E4", "G4", "C5"]], 3.5), tf, 0.06)
    poner(bajo(f("C3"), 3.0), tf, 0.2)
    poner(piano(f("C4"), 3.0), tf, 0.12)
    poner(piano(f("E4"), 3.0), tf, 0.1)
    poner(piano(f("G4"), 3.0), tf, 0.1)

    # reverb: respuesta impulsiva de ruido que decae
    ir_n = int(2.2 * SR)
    ir = rng.standard_normal(ir_n) * np.exp(-np.arange(ir_n) / SR / 0.55)
    ir /= np.sqrt((ir ** 2).sum())
    out = []
    for ch in (L, R):
        nfft = 1 << int(np.ceil(np.log2(len(ch) + ir_n)))
        wet = np.fft.irfft(np.fft.rfft(ch, nfft) * np.fft.rfft(ir, nfft), nfft)[: len(ch)]
        out.append(ch * 0.8 + wet * 0.35)
    st = np.stack(out, 1)[: int(duracion * SR)]
    fade = int(1.5 * SR)
    st[-fade:] *= np.linspace(1, 0, fade)[:, None]
    st /= np.abs(st).max() / 0.85
    return st


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--duracion", type=float, required=True)
    p.add_argument("--bpm", type=float, default=96)
    p.add_argument("--salida", required=True)
    a = p.parse_args()
    st = componer(a.duracion, a.bpm)
    with wave.open(a.salida, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())
    print(a.salida)


if __name__ == "__main__":
    main()
