#!/usr/bin/env python3
"""Edita un reel con el estilo de la marca: cortes de pausas, zooms, subtitulos chicos,
frases grandes (bloque / serif / numero / cta), blanco y negro, efectos de sonido y mejora de imagen.

Uso:
  python3 reel.py plan.json --salida reel-final.mp4 [--muestra 0-20]

El plan (JSON) usa tiempos del VIDEO ORIGINAL (los de la transcripcion):
{
  "video": "reel_retocado.mp4",            # idealmente ya pasado por retoque.py
  "transcripcion": "trans/transcripcion.json",
  "inicio": 2.55, "fin": 120.4,            # que parte del video usar
  "max_pausa": 0.35,                       # pausas mas largas se cortan
  "cortar": [[23.24, 23.52]],              # ademas, sacar estos pedazos (ej: una palabra)
  "correcciones": {"95.98": "Hágase"},     # inicio de palabra -> texto correcto ("" la borra)
  "bn": [[11.45, 20.70]],                  # blanco y negro
  "textos": [
    {"t": [8.3, 10.9], "estilo": "bloque", "texto": "6 PASOS", "zoom": 1.3, "sonido": "boom"},
    {"t": [14.5, 16.1], "estilo": "serif", "texto": "hace *cinco años*"},   # *...* va en cursiva
    {"t": [26.2, 27.0], "estilo": "numero", "texto": "1", "sonido": "pop"},
    {"t": [120.4, 123.0], "estilo": "cta", "texto": "GUARDALO|para leerlo esta noche"}  # | = segunda linea
  ],
  "sonidos": [[6.9, "riser"], [21.22, "ding"]],
  "cola": 2.6                              # segundos de imagen congelada al final (para el CTA)
}
"""
import argparse, json, os, re, subprocess, sys, tempfile

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
FUENTES = os.path.join(AQUI, "..", "fuentes")
SONIDOS = os.path.join(AQUI, "..", "sonidos")
W, H, FPS = 1080, 1920, 30
PASTEL = "&H00A0E9FF"     # #FFE9A0 en formato ASS (BBGGRR)
BLANCO = "&H00FFFFFF"
GLOW = "&H70302018"   # halo oscuro casi transparente y difuminado: solo para leer los textos grandes (los subtitulos van sin sombra)

sys.path.insert(0, AQUI)
from mejorar import filtro as filtro_mejora  # noqa: E402


# ---------- tiempos ----------

def palabras(plan):
    d = json.load(open(plan["transcripcion"], encoding="utf-8"))
    ws = [dict(w) for s in d["segmentos"] for w in s["palabras"]]
    corr = {round(float(k), 2): v for k, v in plan.get("correcciones", {}).items()}
    for w in ws:
        k = round(w["s"], 2)
        if k in corr:
            w["w"] = corr[k]
    ini, fin = plan.get("inicio", 0), plan.get("fin", 1e9)
    return [w for w in ws if w["w"] and w["s"] >= ini - 0.05 and w["e"] <= fin + 0.3]


def armar_tramos(plan, ws):
    """Tramos a conservar: se cortan pausas largas y los pedazos de 'cortar'.
    Ademas se parte en el inicio de cada texto con zoom, para poder cambiar el encuadre ahi."""
    pausa = plan.get("max_pausa", 0.35)
    ini, fin = plan.get("inicio", ws[0]["s"] - 0.1), plan.get("fin", ws[-1]["e"] + 0.3)
    tramos, a = [], ini
    for w0, w1 in zip(ws, ws[1:]):
        if w1["s"] - w0["e"] > pausa:
            tramos.append([a, w0["e"] + 0.12])
            a = w1["s"] - 0.10
    tramos.append([a, fin])
    for c0, c1 in plan.get("cortar", []):
        nuevos = []
        for t0, t1 in tramos:
            if c1 <= t0 or c0 >= t1:
                nuevos.append([t0, t1])
            else:
                if c0 > t0:
                    nuevos.append([t0, c0])
                if c1 < t1:
                    nuevos.append([c1, t1])
        tramos = nuevos
    tramos = [[t0, t1, True] for t0, t1 in tramos if t1 - t0 > 0.15]  # True = viene de un corte
    # puntos donde se puede cambiar el encuadre sin cortar: inicio/fin de textos con zoom y pausas cortas entre frases
    con_zoom = [tx for tx in plan.get("textos", []) if tx.get("zoom")]
    fijos = sorted({x for tx in con_zoom for x in tx["t"]})
    frases = [w1["s"] - 0.05 for w0, w1 in zip(ws, ws[1:])
              if w1["s"] - w0["e"] > 0.12 or re.search(r"[.,;:?!]$", w0["w"])]
    cada = plan.get("cambio_cada", 3.5)
    nuevos = []
    for t0, t1, corte in tramos:
        partes, ult = [t0], t0
        inicios = [w["s"] - 0.04 for w in ws]
        for c in sorted(set(fijos + frases + inicios)):
            if not (t0 + 0.4 < c < t1 - 0.4):
                continue
            libre = not any(abs(c - f) < 1.0 for f in fijos)
            # en una pausa entre frases despues de `cada` s; si no hay pausa, en cualquier palabra despues de cada+1.5 s
            if c in fijos or (libre and ((c in frases and c - ult >= cada) or c - ult >= cada + 1.5)):
                partes.append(c)
                ult = c
        partes.append(t1)
        for k, (p0, p1) in enumerate(zip(partes, partes[1:])):
            nuevos.append([p0, p1, corte if k == 0 else False])
    # zoom: alterna normal / cerrado; durante un texto con zoom manda el del texto
    res, alterna = [], 0
    for t0, t1, corte in nuevos:
        z = None
        for tx in con_zoom:
            if tx["t"][0] - 0.3 <= t0 < tx["t"][1] - 0.05:
                z = tx["zoom"]
        if z is None:
            z = (1.0, 1.15)[alterna % 2]
            alterna += 1
        res.append({"ini": round(t0, 3), "fin": round(t1, 3), "zoom": z, "corte": corte})
    return res


def mapear(t, tramos):
    """Tiempo del original -> tiempo del reel (o None si cae en un corte)."""
    base = 0.0
    for tr in tramos:
        if tr["ini"] <= t <= tr["fin"]:
            return base + t - tr["ini"]
        base += tr["fin"] - tr["ini"]
    return None


def mapear_cerca(t, tramos):
    """Como mapear, pero si cae en un corte usa el inicio del tramo siguiente."""
    m = mapear(t, tramos)
    if m is not None:
        return m
    base = 0.0
    for tr in tramos:
        if tr["ini"] > t:
            return base
        base += tr["fin"] - tr["ini"]
    return base


# ---------- encuadre ----------

_DET = None


def centro_cara(video, t):
    """Centro de la cara (x, y) en un cuadro, en pixeles de W x H. None si no hay cara."""
    global _DET
    import mediapipe as mp
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision
    from retoque import MODELO
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1",
                          "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    if len(raw) != W * H * 3:
        return None
    if _DET is None:
        _DET = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=mpt.BaseOptions(model_asset_path=MODELO), running_mode=vision.RunningMode.IMAGE))
    img = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
    r = _DET.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img)))
    if not r.face_landmarks:
        return None
    p = np.float32([[q.x * W, q.y * H] for q in r.face_landmarks[0]])
    return float(p[:, 0].mean()), float(p[:, 1].mean())


# ---------- subtitulos ASS ----------

def ass_t(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def esc(s):
    return s.replace("{", "(").replace("}", ")")


def cursivas(texto):
    """*palabra* -> cursiva."""
    return re.sub(r"\*(.+?)\*", r"{\\i1}\1{\\i0}", esc(texto))


POP = r"{\fscx55\fscy55\t(0,110,\fscx106\fscy106)\t(110,190,\fscx100\fscy100)}"


def escribir_ass(ruta, ws, tramos, plan, dur_total):
    tam_sub = 58
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Montserrat ExtraBold,{tam_sub},{PASTEL},{PASTEL},&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,90,90,{int(H * 0.36)},1
Style: Bloque,Montserrat Black,165,{PASTEL},{PASTEL},{GLOW},&H00000000,0,0,0,0,100,100,0,0,1,4,0,5,70,70,0,1
Style: Serif,Cormorant Garamond SemiBold,175,{PASTEL},{PASTEL},{GLOW},&H00000000,0,0,0,0,100,100,0,0,1,4,0,5,70,70,0,1
Style: Numero,Montserrat Black,460,{PASTEL},{PASTEL},{GLOW},&H00000000,0,0,0,0,100,100,0,0,1,5,0,5,0,0,0,1
Style: CTA1,Montserrat Black,150,{BLANCO},{BLANCO},{GLOW},&H00000000,0,0,0,0,100,100,0,0,1,4,0,5,60,60,0,1
Style: CTA2,Montserrat ExtraBold,66,{PASTEL},{PASTEL},{GLOW},&H00000000,0,0,0,0,100,100,0,0,1,3,0,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev, ocupado = [], []
    for tx in plan.get("textos", []):
        a = mapear_cerca(tx["t"][0], tramos)
        b = mapear_cerca(tx["t"][1], tramos) if tx["estilo"] != "cta" else dur_total
        if tx["estilo"] == "cta":
            a = dur_total - plan.get("cola", 0) if tx["t"][0] >= plan.get("fin", 1e9) - 0.01 else a
        if b <= a:
            continue
        ocupado.append((a - 0.05, b))
        e = tx["estilo"]
        if e == "numero":
            ev.append(f"Dialogue: 2,{ass_t(a)},{ass_t(b)},Numero,,0,0,0,,{{\\blur8\\pos({W // 2},{int(H * 0.60)})\\fad(0,120)}}{POP}{esc(tx['texto'])}")
        elif e == "bloque":
            pal = tx["texto"].replace("|", " ").split()
            # palabras que aparecen de a una; lineas con "|" o de hasta ~11 caracteres
            if "|" in tx["texto"]:
                lineas = [x.strip() for x in tx["texto"].split("|")]
            else:
                lineas, l = [], ""
                for p in pal:
                    if l and len(l) + 1 + len(p) > 11:
                        lineas.append(l)
                        l = p
                    else:
                        l = (l + " " + p).strip()
                lineas.append(l)
            # que la linea mas larga entre en el ancho (Montserrat Black ~0.78 del tamanio por letra)
            tam = min(165, int(940 / (0.78 * max(len(x) for x in lineas))))
            paso = min(0.22, (b - a) * 0.5 / max(1, len(pal)))
            for k in range(len(pal)):
                ini = a + k * paso
                fin = a + (k + 1) * paso if k + 1 < len(pal) else b
                vis, n = [], 0
                for ln in lineas:
                    ps = []
                    for p in ln.split():
                        ps.append(esc(p) if n <= k else "{\\alpha&HFF&}" + esc(p) + "{\\alpha&H00&}")
                        n += 1
                    vis.append(" ".join(ps))
                pop = POP if k == 0 else ""
                fade = "\\fad(0,120)" if k + 1 == len(pal) else ""
                ev.append(f"Dialogue: 2,{ass_t(ini)},{ass_t(fin)},Bloque,,0,0,0,,{{\\blur8\\fs{tam}\\pos({W // 2},{int(H * 0.56)}){fade}}}{pop}" + "\\N".join(vis))
        elif e == "serif":
            txt = "\\N".join(cursivas(x) for x in tx["texto"].split("|"))
            ev.append(f"Dialogue: 2,{ass_t(a)},{ass_t(b)},Serif,,0,0,0,,{{\\blur8\\pos({W // 2},{int(H * 0.57)})\\fad(150,150)}}{txt}")
        elif e == "cta":
            l1, _, l2 = tx["texto"].partition("|")
            ev.append(f"Dialogue: 2,{ass_t(a)},{ass_t(b)},CTA1,,0,0,0,,{{\\blur8\\pos({W // 2},{int(H * 0.53)})}}{POP}{esc(l1)}")
            if l2:
                ev.append(f"Dialogue: 2,{ass_t(a + 0.25)},{ass_t(b)},CTA2,,0,0,0,,{{\\blur8\\pos({W // 2},{int(H * 0.53) + 135})\\fad(150,0)}}{esc(l2)}")

    # subtitulos chicos: bloques de 2-3 palabras, ocultos mientras hay un texto grande
    def tapado(t0, t1):
        return any(t0 < b and t1 > a for a, b in ocupado)

    bloques, actual = [], []
    for w in ws:
        t = mapear(w["s"], tramos)
        if t is None:
            continue
        e = (mapear(w["e"], tramos) or t + 0.25)
        x = {"w": re.sub(r"^\d+\.$", "", w["w"]), "s": t, "e": e}
        if not x["w"]:
            continue
        txt = " ".join(y["w"] for y in actual + [x])
        if actual and (len(actual) >= 3 or len(txt) > 20 or x["s"] - actual[-1]["e"] > 0.5):
            bloques.append(actual)
            actual = []
        actual.append(x)
        if re.search(r"[.?!,]$", x["w"]) and len(actual) >= 2:
            bloques.append(actual)
            actual = []
    if actual:
        bloques.append(actual)
    for i, bl in enumerate(bloques):
        a = bl[0]["s"]
        sig = bloques[i + 1][0]["s"] if i + 1 < len(bloques) else bl[-1]["e"] + 0.4
        b = sig if sig - bl[-1]["e"] < 0.6 else bl[-1]["e"] + 0.25
        if tapado(a, b):
            continue
        txt = " ".join(re.sub(r"[.,;:]+$", "", y["w"]) for y in bl)
        ev.append(f"Dialogue: 1,{ass_t(a)},{ass_t(b)},Sub,,0,0,0,,{esc(txt)}")
    open(ruta, "w", encoding="utf-8").write(cab + "\n".join(ev) + "\n")


# ---------- render ----------

def main():
    p = argparse.ArgumentParser()
    p.add_argument("plan")
    p.add_argument("--salida", required=True)
    p.add_argument("--muestra", default=None, help="renderiza solo un rango del reel final, ej 0-20 (para probar)")
    a = p.parse_args()
    plan = json.load(open(a.plan, encoding="utf-8"))
    video = plan["video"]
    ws = palabras(plan)
    tramos = armar_tramos(plan, ws)
    dur = sum(t["fin"] - t["ini"] for t in tramos)
    cola = plan.get("cola", 0)
    total = dur + cola
    print(f"{len(tramos)} tramos, {dur:.1f}s de video + {cola}s de cola", file=sys.stderr)

    # encuadre: centro de la cara una vez por zona (cada ~8 s)
    centros = {}
    for tr in tramos:
        clave = int(tr["ini"] // 8)
        if clave not in centros:
            centros[clave] = centro_cara(video, (tr["ini"] + tr["fin"]) / 2) or (W / 2, H * 0.38)
        tr["cara"] = centros[clave]

    mejora, info = filtro_mejora(video)
    print("mejora:", info, file=sys.stderr)

    entradas, partes = [], []
    for i, tr in enumerate(tramos):
        d = tr["fin"] - tr["ini"]
        entradas += ["-ss", f"{tr['ini']:.3f}", "-t", f"{d:.3f}", "-i", video]
        z = tr["zoom"]
        cw, ch = int(W / z) // 2 * 2, int(H / z) // 2 * 2
        cx, cy = tr["cara"]
        x = int(min(max(cx - cw / 2, 0), W - cw))
        y = int(min(max(cy - ch * 0.40, 0), H - ch))
        partes.append(f"[{i}:v]scale={W}:{H},crop={cw}:{ch}:{x}:{y},scale={W}:{H}:flags=lanczos,setsar=1,fps={FPS}[v{i}];"
                      f"[{i}:a]aresample=48000,asetpts=PTS-STARTPTS"
                      + (",afade=t=in:d=0.03" if tr["corte"] else "")
                      + (f",afade=t=out:st={max(0, d - 0.04):.3f}:d=0.04" if i + 1 == len(tramos) or tramos[i + 1]["corte"] else "")
                      + f"[a{i}]")
    n = len(tramos)
    f = ";".join(partes) + ";" + "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac];"
    bn = []
    for b0, b1 in plan.get("bn", []):
        x0, x1 = mapear_cerca(b0, tramos), mapear_cerca(b1, tramos)
        bn.append(f"between(t,{x0:.3f},{x1:.3f})")
    cadena = f"[vc]{mejora}"
    if bn:
        cadena += f",hue=s=0:enable='{'+'.join(bn)}'"
    if cola:
        cadena += f",tpad=stop_mode=clone:stop_duration={cola}"
    tmp = tempfile.mkdtemp()
    ass = os.path.join(tmp, "reel.ass")
    escribir_ass(ass, ws, tramos, plan, total)
    f += cadena + f",format=yuv420p,subtitles='{ass}':fontsdir='{FUENTES}'[vout];"

    # audio: voz normalizada + efectos de sonido
    sfx = []
    for tx in plan.get("textos", []):
        if tx.get("sonido"):
            t = mapear_cerca(tx["t"][0], tramos) if tx["estilo"] != "cta" else total - cola
            sfx.append((t, tx["sonido"], tx.get("volumen", 0.30)))
        if tx.get("zoom") and tx["estilo"] == "numero":
            sfx.append((max(0, mapear_cerca(tx["t"][0], tramos) - 0.18), "whoosh", 0.22))
    for t, nombre, *vol in plan.get("sonidos", []):
        sfx.append((mapear_cerca(t, tramos), nombre, vol[0] if vol else 0.30))
    f += f"[ac]loudnorm=I=-16:TP=-2:LRA=11,aresample=48000,apad=whole_dur={total:.3f}[voz];"
    mezcla = "[voz]"
    for k, (t, nombre, vol) in enumerate(sfx):
        entradas += ["-i", os.path.join(SONIDOS, nombre + ".wav")]
        ms = int(max(0, t) * 1000)
        f += f"[{n + k}:a]volume={vol},adelay={ms}|{ms}[s{k}];"
        mezcla += f"[s{k}]"
    f += f"{mezcla}amix=inputs={1 + len(sfx)}:normalize=0:duration=first,alimiter=limit=0.95[aout]"

    extra = []
    if a.muestra:
        m0, m1 = (float(x) for x in a.muestra.split("-"))
        extra = ["-ss", str(m0), "-t", str(m1 - m0)]
    cmd = ["ffmpeg", "-y", "-v", "error", "-stats", *entradas, "-filter_complex", f, "-map", "[vout]", "-map", "[aout]", "-map_chapters", "-1", "-map_metadata", "-1",
           *extra, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1", "-preset", "medium", "-crf", "19", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", a.salida]
    subprocess.run(cmd, check=True)
    json.dump({"tramos": tramos, "sonidos": sfx}, open(a.salida + ".plan.json", "w"), indent=1)
    print(a.salida)


if __name__ == "__main__":
    main()
