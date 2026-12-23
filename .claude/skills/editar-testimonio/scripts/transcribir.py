#!/usr/bin/env python3
"""Transcribe un video (o audio) con marcas de tiempo por palabra.

Uso:
  python3 transcribir.py VIDEO --salida CARPETA [--modelo medium] [--idioma es]

Genera en CARPETA:
  transcripcion.json  -> segmentos con palabras y tiempos (lo usa editar.py)
  transcripcion.txt   -> texto legible con [HH:MM:SS] por segmento, para leer la clase
"""
import argparse, json, os, subprocess, sys, time


def hms(t):
    t = int(t)
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--salida", required=True)
    p.add_argument("--modelo", default="medium", help="tiny|base|small|medium|large-v3")
    p.add_argument("--idioma", default="es")
    p.add_argument("--desde", type=float, default=None, help="segundos: transcribir solo desde aca")
    p.add_argument("--hasta", type=float, default=None, help="segundos: transcribir solo hasta aca")
    a = p.parse_args()

    os.makedirs(a.salida, exist_ok=True)
    wav = os.path.join(a.salida, "audio16k.wav")
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if a.desde is not None:
        cmd += ["-ss", str(a.desde)]
    if a.hasta is not None:
        cmd += ["-to", str(a.hasta)]
    cmd += ["-i", a.video, "-vn", "-ac", "1", "-ar", "16000", wav]
    subprocess.run(cmd, check=True)
    offset = a.desde or 0.0

    from faster_whisper import WhisperModel
    modelo = WhisperModel(a.modelo, device="cpu", compute_type="int8",
                          cpu_threads=os.cpu_count() or 4)
    t0 = time.time()
    import wave, numpy as np
    with wave.open(wav, "rb") as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    segs, info = modelo.transcribe(
        audio, language=a.idioma, word_timestamps=True, vad_filter=True,
        beam_size=5, condition_on_previous_text=False,
    )
    salida, lineas = [], []
    for s in segs:
        palabras = [{"w": w.word.strip(), "s": round(w.start + offset, 3),
                     "e": round(w.end + offset, 3)} for w in (s.words or []) if w.word.strip()]
        seg = {"s": round(s.start + offset, 3), "e": round(s.end + offset, 3),
               "texto": s.text.strip(), "palabras": palabras}
        salida.append(seg)
        # una linea por frase, con el tiempo exacto de su primera palabra
        frase = []
        for w in palabras:
            frase.append(w)
            fin_frase = w["w"][-1] in ".?!" or (w["w"][-1] in ",;:" and len(frase) >= 10)
            if fin_frase or len(frase) >= 25:
                lineas.append(f"[{hms(frase[0]['s'])}.{int(frase[0]['s'] % 1 * 10)}] " + " ".join(x["w"] for x in frase))
                frase = []
        if frase:
            lineas.append(f"[{hms(frase[0]['s'])}.{int(frase[0]['s'] % 1 * 10)}] " + " ".join(x["w"] for x in frase))
        print(f"\r  transcripto hasta {hms(seg['e'])} / {hms(info.duration + offset)}",
              end="", file=sys.stderr, flush=True)
    print(f"\n  listo en {time.time() - t0:.0f}s", file=sys.stderr)

    with open(os.path.join(a.salida, "transcripcion.json"), "w", encoding="utf-8") as f:
        json.dump({"video": os.path.abspath(a.video), "segmentos": salida}, f,
                  ensure_ascii=False, indent=1)
    with open(os.path.join(a.salida, "transcripcion.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")
    os.remove(wav)
    print(os.path.join(a.salida, "transcripcion.txt"))


if __name__ == "__main__":
    main()
