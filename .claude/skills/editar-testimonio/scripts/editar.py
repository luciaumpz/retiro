#!/usr/bin/env python3
"""Corta uno o varios tramos de un video y le quema subtitulos estilo redes.

Paso 1 - generar subtitulos editables (para corregir nombres o errores):
  python3 editar.py VIDEO --transcripcion transcripcion.json \
      --tramos "12:30-13:45,14:10-14:50" --solo-subtitulos subtitulos.json

Paso 2 - renderizar:
  python3 editar.py VIDEO --transcripcion transcripcion.json \
      --tramos "12:30-13:45,14:10-14:50" --subtitulos subtitulos.json \
      --formato vertical --encuadre 960,0,960,1080 --titulo "Testimonio" \
      --salida testimonio.mp4

Formatos: vertical (1080x1920, reels/historias), cuadrado (1080x1080), horizontal (1920x1080).
--encuadre x,y,ancho,alto recorta el video original antes (ej: el cuadro de una persona en
la vista galeria de Zoom). Lo que no llena la pantalla se rellena con el mismo video desenfocado.
"""
import argparse, json, os, re, subprocess, sys, tempfile

FUENTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fuentes")


def color_ass(hexa):
    """#RRGGBB -> &H00BBGGRR (formato de color de ASS)"""
    h = hexa.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


FORMATOS = {"vertical": (1080, 1920), "cuadrado": (1080, 1080), "horizontal": (1920, 1080)}


def a_segundos(t):
    partes = [float(x) for x in t.strip().split(":")]
    s = 0.0
    for x in partes:
        s = s * 60 + x
    return s


def parse_tramos(txt):
    tramos = []
    for t in txt.split(","):
        ini, fin = t.split("-")
        tramos.append((a_segundos(ini), a_segundos(fin)))
    return tramos


def palabras_de(transcripcion):
    with open(transcripcion, encoding="utf-8") as f:
        data = json.load(f)
    return [w for s in data["segmentos"] for w in s["palabras"]]


def ajustar_a_palabras(tramos, palabras, pre=0.15, post=0.35):
    """Mueve cada corte al borde de palabra mas cercano para no cortar a mitad de una."""
    res = []
    for ini, fin in tramos:
        dentro = [w for w in palabras if w["e"] > ini + 0.05 and w["s"] < fin - 0.05]
        if not dentro:
            sys.exit(f"No hay palabras entre {ini} y {fin}")
        a = max(0.0, dentro[0]["s"] - pre)
        b = dentro[-1]["e"] + post
        res.append({"ini": round(a, 3), "fin": round(b, 3), "palabras": dentro})
    return res


def armar_bloques(tramos, max_chars, max_palabras):
    """Agrupa palabras en bloques cortos, con tiempos ya relativos al clip final."""
    bloques, base = [], 0.0
    for tr in tramos:
        actual = []
        for w in tr["palabras"]:
            ws = {"w": w["w"], "s": round(w["s"] - tr["ini"] + base, 3),
                  "e": round(w["e"] - tr["ini"] + base, 3)}
            texto = " ".join(x["w"] for x in actual + [ws])
            corta = actual and (len(texto) > max_chars or len(actual) >= max_palabras
                                or ws["s"] - actual[-1]["e"] > 0.6)
            if corta:
                bloques.append(actual)
                actual = []
            actual.append(ws)
            if re.search(r"[.?!]$", ws["w"]) or (re.search(r"[,;:]$", ws["w"]) and len(actual) >= 2):
                bloques.append(actual)
                actual = []
        if actual:
            bloques.append(actual)
        base += tr["fin"] - tr["ini"]
    return [{"s": b[0]["s"], "e": b[-1]["e"], "palabras": b} for b in bloques]


def limpiar(p):
    return re.sub(r"[.,;:]+$", "", p)


def ass_tiempo(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def ass_escape(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")")


def escribir_ass(bloques, ruta, ancho, alto, resaltar, titulo, mayusculas, color, color_res, borde=True):
    c, cr = color_ass(color), color_ass(color_res)
    tam = int(ancho * (0.075 if ancho < alto else 0.05))
    margen = int(alto * (0.20 if ancho < alto else 0.08))
    grosor, sombra = (max(3, tam // 12), 2) if borde else (0, 0)
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {ancho}
PlayResY: {alto}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Montserrat ExtraBold,{tam},{c},{c},&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{grosor},{sombra},2,60,60,{margen},1
Style: Titulo,Montserrat Black,{int(tam * 0.9)},{c},{c},&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,{grosor},0,8,60,60,{int(alto * 0.07)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    fin_total = bloques[-1]["e"] + 0.5 if bloques else 0
    if titulo:
        ev.append(f"Dialogue: 0,{ass_tiempo(0)},{ass_tiempo(fin_total)},Titulo,,0,0,0,,{ass_escape(titulo)}")
    for i, b in enumerate(bloques):
        ps = [limpiar(p["w"]) for p in b["palabras"]]
        if mayusculas:
            ps = [p.upper() for p in ps]
        ps = [ass_escape(p) for p in ps]
        # el bloque queda en pantalla hasta que arranca el siguiente (si la pausa es corta)
        sig = bloques[i + 1]["s"] if i + 1 < len(bloques) else b["e"] + 0.4
        fin_b = sig if sig - b["e"] < 0.8 else b["e"] + 0.3
        if not resaltar:
            ev.append(f"Dialogue: 0,{ass_tiempo(b['s'])},{ass_tiempo(fin_b)},Sub,,0,0,0,,{' '.join(ps)}")
            continue
        pal = b["palabras"]
        for j, p in enumerate(pal):
            ini = b["s"] if j == 0 else p["s"]
            fin = pal[j + 1]["s"] if j + 1 < len(pal) else fin_b
            txt = " ".join("{\\c" + cr + "&}" + w + "{\\c" + c + "&}" if k == j else w
                           for k, w in enumerate(ps))
            ev.append(f"Dialogue: 0,{ass_tiempo(ini)},{ass_tiempo(fin)},Sub,,0,0,0,,{txt}")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(cab + "\n".join(ev) + "\n")


def a_tiempo_clip(t, tramos):
    """Pasa un tiempo del video original al tiempo del clip final."""
    base = 0.0
    for tr in tramos:
        if tr["ini"] - 0.5 <= t <= tr["fin"] + 0.5:
            return base + min(max(t, tr["ini"]), tr["fin"]) - tr["ini"]
        base += tr["fin"] - tr["ini"]
    sys.exit(f"El tiempo {t} no cae dentro de ningun tramo")


def render(video, tramos, ass, formato, encuadre, salida, cubrir=()):
    W, H = FORMATOS[formato]
    # cada tramo entra como una lectura aparte del original (busqueda rapida, poca memoria,
    # y permite tramos en cualquier orden)
    entradas, partes = [], []
    for i, tr in enumerate(tramos):
        d = tr["fin"] - tr["ini"]
        entradas += ["-ss", f"{tr['ini']:.3f}", "-t", f"{d:.3f}", "-i", video]
        partes.append(f"[{i}:v]setpts=PTS-STARTPTS[v{i}];"
                      f"[{i}:a]asetpts=PTS-STARTPTS,"
                      f"afade=t=in:d=0.08,afade=t=out:st={max(0, d - 0.12):.3f}:d=0.12[a{i}]")
    n = len(tramos)
    f = ";".join(partes) + ";"
    f += "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac];"
    rec = f"crop={encuadre}," if encuadre else ""
    f += (f"[vc]{rec}fps=30,split[a1][a2];"
          f"[a1]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=40:2,eq=brightness=-0.08[fondo];"
          f"[a2]scale={W}:{H}:force_original_aspect_ratio=decrease[frente];"
          f"[fondo][frente]overlay=(W-w)/2:(H-h)/2,setsar=1[base0];")
    for k, (img, a, b) in enumerate(cubrir):
        d = b - a
        entradas += ["-framerate", "30", "-loop", "1", "-t", f"{d + 0.1:.3f}", "-i", img]
        # imagen a pantalla completa con un zoom lento, que entra y sale con un fundido corto
        f += (f"[{n + k}:v]split[ci{k}][cf{k}];"
              f"[ci{k}]scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},boxblur=60:2,eq=brightness=-0.08[cb{k}];"
              f"[cf{k}]scale={W * 2}:{H * 2}:force_original_aspect_ratio=decrease[cc{k}];"
              f"[cb{k}][cc{k}]overlay=(W-w)/2:(H-h)/2,"
              f"zoompan=z='1+0.06*on/({d:.3f}*30)':d=1:s={W}x{H}:fps=30,"
              f"format=yuva420p,fade=t=in:d=0.25:alpha=1,fade=t=out:st={max(0, d - 0.25):.3f}:d=0.25:alpha=1,"
              f"setpts=PTS-STARTPTS+{a:.3f}/TB[img{k}];"
              f"[base{k}][img{k}]overlay=0:0:eof_action=pass:enable='between(t,{a:.3f},{b:.3f})'[base{k + 1}];")
    f += (f"[base{len(cubrir)}]format=yuv420p,subtitles='{ass}':fontsdir='{FUENTES}'[vout];"
          f"[ac]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]")
    cmd = ["ffmpeg", "-y", "-v", "error", "-stats", *entradas, "-filter_complex", f,
           "-map", "[vout]", "-map", "[aout]", "-map_chapters", "-1", "-map_metadata", "-1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1", "-preset", "medium", "-crf", "20",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", salida]
    subprocess.run(cmd, check=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--transcripcion", required=True)
    p.add_argument("--tramos", required=True, help='"MM:SS-MM:SS,..." o "HH:MM:SS-HH:MM:SS"')
    p.add_argument("--formato", default="vertical", choices=FORMATOS)
    p.add_argument("--encuadre", default=None, help="x,y,ancho,alto en pixeles del original")
    p.add_argument("--titulo", default=None)
    p.add_argument("--cubrir", action="append", default=[],
                   help='"imagen.png@MM:SS-MM:SS" (tiempos del original): tapa ese momento con la imagen. Se puede repetir')
    p.add_argument("--color", default="#FFE9A0", help="color del texto (#RRGGBB). Default: amarillo pastel")
    p.add_argument("--color-resaltado", default="#FFFFFF", help="color de la palabra que se esta diciendo")
    p.add_argument("--sin-resaltado", action="store_true")
    p.add_argument("--sin-borde", action="store_true", help="letra limpia: sin contorno negro ni sombra")
    p.add_argument("--mayusculas", action="store_true")
    p.add_argument("--solo-subtitulos", default=None, help="escribe el JSON editable y termina")
    p.add_argument("--subtitulos", default=None, help="usa un JSON de subtitulos ya corregido")
    p.add_argument("--salida", default="testimonio.mp4")
    a = p.parse_args()

    W, H = FORMATOS[a.formato]
    tramos = ajustar_a_palabras(parse_tramos(a.tramos), palabras_de(a.transcripcion))
    dur = sum(t["fin"] - t["ini"] for t in tramos)
    print(f"Tramos ajustados: {[(t['ini'], t['fin']) for t in tramos]}  duracion: {dur:.1f}s",
          file=sys.stderr)

    if a.subtitulos:
        with open(a.subtitulos, encoding="utf-8") as fh:
            bloques = json.load(fh)
    else:
        bloques = armar_bloques(tramos, max_chars=22 if W < H else 32, max_palabras=4 if W < H else 6)

    if a.solo_subtitulos:
        with open(a.solo_subtitulos, "w", encoding="utf-8") as fh:
            json.dump(bloques, fh, ensure_ascii=False, indent=1)
        for b in bloques:
            print(f"{b['s']:7.2f}  {' '.join(w['w'] for w in b['palabras'])}")
        return

    enc = None
    if a.encuadre:
        x, y, w, h = [int(v) for v in a.encuadre.split(",")]
        enc = f"{w}:{h}:{x}:{y}"
    with tempfile.TemporaryDirectory() as tmp:
        ass = os.path.join(tmp, "subs.ass")
        escribir_ass(bloques, ass, W, H, not a.sin_resaltado, a.titulo, a.mayusculas, a.color, a.color_resaltado, not a.sin_borde)
        cubrir = []
        for c in a.cubrir:
            img, rango = c.rsplit("@", 1)
            ini, fin = rango.split("-")
            cubrir.append((img, a_tiempo_clip(a_segundos(ini), tramos), a_tiempo_clip(a_segundos(fin), tramos)))
        render(a.video, tramos, ass, a.formato, enc, a.salida, cubrir)
    print(a.salida)


if __name__ == "__main__":
    main()
