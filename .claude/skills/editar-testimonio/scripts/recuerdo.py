#!/usr/bin/env python3
"""Video recuerdo (familia, viaje, evento): clips cortos en orden, fundidos suaves, musica de fondo
que baja cuando hay voces que valen la pena, mejora de luz y titulos elegantes al principio y al final.

Uso:
  python3 recuerdo.py plan.json --salida recuerdo.mp4

plan.json:
{
  "bpm": 96,                    # los cortes caen en el pulso de la musica (1 tiempo = 60/bpm s)
  "fundido": 0.4,               # segundos de cada fundido entre clips
  "musica": "musica.wav",       # opcional; si falta se compone con musica_navidad.py
  "titulo": "Navidad|*2026*",   # | = segunda linea, *...* = cursiva
  "cierre": "Feliz *Navidad*",
  "clips": [
    {"video": "orig/a.mp4", "ini": 2.0, "tiempos": 6},              # 6 tiempos de musica
    {"video": "orig/b.mp4", "ini": 5.4, "tiempos": 8, "voz": true}   # se escucha el sonido original
  ]
}
Los clips sin "voz" llevan su sonido original muy bajito (ambiente) debajo de la musica.
"""
import argparse, json, os, re, subprocess, sys, tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from mejorar import filtro as filtro_mejora  # noqa: E402

FUENTES = os.path.join(AQUI, "..", "fuentes")
W, H, FPS = 1080, 1920, 30


def volumen_medio(video, ini, dur):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-ss", f"{ini}", "-t", f"{dur}", "-i", video, "-vn",
                        "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.search(r"mean_volume: (-?[\d.]+) dB", r)
    return float(m.group(1)) if m else -40.0


def ass_texto(t):
    t = t.replace("{", "(").replace("}", ")")
    t = re.sub(r"\*(.+?)\*", r"{\\i1}\1{\\i0}", t)
    return t.replace("|", "\\N")


def ass_t(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("plan")
    p.add_argument("--salida", required=True)
    p.add_argument("--sin-musica", action="store_true", help="version solo con el sonido original")
    a = p.parse_args()
    plan = json.load(open(a.plan, encoding="utf-8"))
    beat = 60.0 / plan.get("bpm", 96)
    xf = plan.get("fundido", 0.4)
    clips = plan["clips"]
    n = len(clips)
    efect = [c["tiempos"] * beat for c in clips]          # lo que ocupa cada clip en la linea de tiempo
    total = sum(efect) + xf                                # el ultimo dura su parte + el fundido a negro
    tmp = tempfile.mkdtemp()

    mejoras = {}
    entradas, f = [], []
    for i, c in enumerate(clips):
        dur = efect[i] + xf
        if c["video"] not in mejoras:
            mejoras[c["video"]] = filtro_mejora(c["video"], 1.0)[0]
        entradas += ["-ss", f"{c['ini']:.3f}", "-t", f"{dur:.3f}", "-i", c["video"]]
        f.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},"
                 f"{mejoras[c['video']]},format=yuv420p,trim=duration={dur:.3f},setpts=PTS-STARTPTS[v{i}]")
        # sonido original: voces a un nivel claro, el resto como ambiente bajito
        objetivo = -20.0 if c.get("voz") else -38.0
        g = objetivo - volumen_medio(c["video"], c["ini"], dur)
        g = max(-40.0, min(18.0, g))
        f.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,highpass=f=80,volume={g:.1f}dB,"
                 f"atrim=duration={dur:.3f},asetpts=PTS-STARTPTS,apad=whole_dur={dur:.3f}[a{i}]")
    # fundidos encadenados
    prev, off = "v0", 0.0
    for i in range(1, n):
        off += efect[i - 1]
        f.append(f"[{prev}][v{i}]xfade=transition=fade:duration={xf}:offset={off:.3f}[x{i}]")
        prev = f"x{i}"
    f.append(f"[{prev}]fade=t=in:st=0:d=0.6,fade=t=out:st={total - 1.2:.3f}:d=1.2[vf]")
    prev = "a0"
    for i in range(1, n):
        f.append(f"[{prev}][a{i}]acrossfade=d={xf}:c1=tri:c2=tri[ax{i}]")
        prev = f"ax{i}"
    f.append(f"[{prev}]atrim=duration={total:.3f},afade=t=out:st={total - 1.2:.3f}:d=1.2[orig]")

    # titulos
    ass = os.path.join(tmp, "t.ass")
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: T,Cormorant Garamond SemiBold,215,&H00F5FBFF,&H00F5FBFF,&H90201810,&H00000000,0,0,0,0,100,100,2,0,1,5,0,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    if plan.get("titulo"):
        ev.append(f"Dialogue: 0,{ass_t(0.5)},{ass_t(min(4.2, efect[0]))},T,,0,0,0,,"
                  f"{{\\blur10\\fad(700,600)\\pos({W // 2},{int(H * 0.45)})}}{ass_texto(plan['titulo'])}")
    if plan.get("cierre"):
        ini = max(total - 4.2, total - efect[-1])
        ev.append(f"Dialogue: 0,{ass_t(ini)},{ass_t(total)},T,,0,0,0,,"
                  f"{{\\blur10\\fad(800,0)\\pos({W // 2},{int(H * 0.45)})}}{ass_texto(plan['cierre'])}")
    open(ass, "w", encoding="utf-8").write(cab + "\n".join(ev) + "\n")
    f.append(f"[vf]subtitles='{ass}':fontsdir='{FUENTES}'[vout]")

    # musica que baja (a 25 %) mientras hay voces
    if a.sin_musica:
        f.append("[orig]loudnorm=I=-16:TP=-1.5,aresample=48000[aout]")
    else:
        musica = plan.get("musica")
        if not musica:
            musica = os.path.join(tmp, "musica.wav")
            subprocess.run([sys.executable, os.path.join(AQUI, "musica_navidad.py"), "--duracion", f"{total:.2f}",
                            "--bpm", str(plan.get("bpm", 96)), "--salida", musica], check=True)
        entradas += ["-i", musica]
        ventanas, t = [], 0.0
        for i, c in enumerate(clips):
            if c.get("voz"):
                a0, b0 = t, t + efect[i] + xf
                ventanas.append(f"clip((t-{a0:.2f})/0.5,0,1)*clip(({b0:.2f}-t)/0.5,0,1)")
            t += efect[i]
        duck = "0"
        for v in ventanas:
            duck = f"max({duck},{v})"
        f.append(f"[{n}:a]atrim=duration={total:.3f},volume='1-0.72*{duck}':eval=frame[mus]")
        f.append("[orig][mus]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-16:TP=-1.5:LRA=11,"
                 "aresample=48000[aout]")
    cmd = ["ffmpeg", "-y", "-v", "error", "-stats", *entradas, "-filter_complex", ";".join(f),
           "-map", "[vout]", "-map", "[aout]", "-map_chapters", "-1", "-map_metadata", "-1",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1", "-preset", "medium", "-crf", "20", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", a.salida]
    subprocess.run(cmd, check=True)
    print(f"{a.salida}  ({total:.1f} s, {n} clips)")


if __name__ == "__main__":
    main()
