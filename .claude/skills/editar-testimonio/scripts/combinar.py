#!/usr/bin/env python3
"""Une tramos de VARIOS videos en un solo testimonio vertical con subtitulos (mismo estilo que editar.py).

Sirve cuando los testimonios estan repartidos en distintos archivos, o cuando el encuadre cambia
entre tramos (por ejemplo, pantalla filmada con el celu en mano).

Uso:
  python3 combinar.py plan.json --salida testimonio.mp4

plan.json:
{
  "correcciones": {"largo:579.76": "reels", "largo:28.90": ""},   # fuente:inicio de palabra -> texto ("" la borra)
  "fuentes": {
    "largo": {"video": "largo.mp4", "transcripciones": [["t_ini/transcripcion.json", 0], ["t_fin/transcripcion.json", 525]]},
    "corto": {"video": "corto.mp4", "transcripciones": [["t_corto/transcripcion.json", 0]]}
  },
  "tramos": [
    {"fuente": "largo", "ini": 21.45, "fin": 25.05, "encuadre": "0,1270,800,650"},
    ...
  ]
}
Las transcripciones llevan un desfase (segundos) por si se transcribio un pedazo del video.
"encuadre" = x,y,ancho,alto en pixeles del video tal como se ve (ya rotado). Se agranda al ancho del
video final y se completa arriba y abajo con el mismo cuadro difuminado.
"""
import argparse, json, os, subprocess, sys, tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from editar import armar_bloques, escribir_ass, FUENTES  # noqa: E402
from mejorar import filtro as filtro_mejora  # noqa: E402

W, H = 1080, 1920


def palabras_fuente(f, nombre, corr):
    ws = []
    for ruta, off in f["transcripciones"]:
        d = json.load(open(ruta, encoding="utf-8"))
        for s in d["segmentos"]:
            for w in s["palabras"]:
                ws.append({"w": w["w"], "s": w["s"] + off, "e": w["e"] + off})
    for w in ws:
        k = f"{nombre}:{w['s']:.2f}"
        if k in corr:
            w["w"] = corr[k]
    return sorted(ws, key=lambda w: w["s"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("plan")
    p.add_argument("--salida", required=True)
    p.add_argument("--sin-mejora", action="store_true")
    a = p.parse_args()
    plan = json.load(open(a.plan, encoding="utf-8"))
    corr = plan.get("correcciones", {})
    pal = {n: palabras_fuente(f, n, corr) for n, f in plan["fuentes"].items()}
    mejoras = {n: ("" if a.sin_mejora else filtro_mejora(f["video"], 0.8)[0] + ",")
               for n, f in plan["fuentes"].items()}

    tramos, entradas, partes = [], [], []
    for i, tr in enumerate(plan["tramos"]):
        ini, fin = tr["ini"], tr["fin"]
        ws = [w for w in pal[tr["fuente"]] if w["w"] and w["s"] >= ini - 0.05 and w["s"] < fin - 0.05]
        tramos.append({"ini": ini, "fin": fin, "palabras": ws})
        entradas += ["-ss", f"{ini:.3f}", "-t", f"{fin - ini:.3f}", "-i", plan["fuentes"][tr["fuente"]]["video"]]
        x, y, w, h = (int(v) for v in tr["encuadre"].split(","))
        alto_fg = int(h * W / w) // 2 * 2
        y_fg = (H - alto_fg) // 2 - int(H * 0.04)
        partes.append(
            f"[{i}:v]{mejoras[tr['fuente']]}crop={w}:{h}:{x}:{y},setsar=1,split[f{i}][b{i}];"
            f"[b{i}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:3,eq=brightness=-0.06[bb{i}];"
            f"[f{i}]scale={W}:{alto_fg}:flags=lanczos[ff{i}];"
            f"[bb{i}][ff{i}]overlay=0:{y_fg},setsar=1,fps=30,format=yuv420p[v{i}];"
            # la limpieza de voz (ruido, volumen parejo) va despues de unir: dynaudnorm necesita contexto
            f"[{i}:a]aresample=48000,asetpts=PTS-STARTPTS,"
            f"afade=t=in:d=0.03,afade=t=out:st={max(0, fin - ini - 0.04):.3f}:d=0.04[a{i}]")
    n = len(tramos)
    tmp = tempfile.mkdtemp()
    ass = os.path.join(tmp, "subs.ass")
    bloques = armar_bloques(tramos, 22, 4)
    escribir_ass(bloques, ass, W, H, False, None, False, "#FFE9A0", "#FFFFFF", borde=False)
    f = ";".join(partes) + ";" + "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac];"
    f += f"[vc]subtitles='{ass}':fontsdir='{FUENTES}'[vout];[ac]highpass=f=90,afftdn=nf=-25,dynaudnorm=f=150:g=15:p=0.9,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]"
    cmd = ["ffmpeg", "-y", "-v", "error", "-stats", *entradas, "-filter_complex", f,
           "-map", "[vout]", "-map", "[aout]", "-map_chapters", "-1", "-map_metadata", "-1",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
           "-movflags", "+faststart", a.salida]
    subprocess.run(cmd, check=True)
    dur = sum(t["fin"] - t["ini"] for t in tramos)
    print(f"{a.salida}  ({dur:.1f} s, {n} tramos)")


if __name__ == "__main__":
    main()
