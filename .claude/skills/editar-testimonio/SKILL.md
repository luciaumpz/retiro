---
name: editar-testimonio
description: Edita la grabación de una clase (Zoom, Meet, etc.) para sacar el mejor fragmento de un testimonio y devolver un video corto con subtítulos quemados, listo para redes (reel/historia vertical, cuadrado u horizontal). Usala cuando pidan "sacar el testimonio", "cortar la mejor parte de la clase", "hacer un reel con subtítulos" o editar un video a partir de lo que se dice en él.
---

# Editar testimonio de una clase

Flujo: video → transcripción con tiempos por palabra → elegir el mejor fragmento → encuadre → subtítulos corregidos → render → revisión → entrega.

Los scripts están en `.claude/skills/editar-testimonio/scripts/`. Trabajá en `videos/` dentro del repo (está en `.gitignore`: los videos nunca se commitean).

## 0. Dependencias

```bash
which ffmpeg && python3 -c "import faster_whisper" || pip install -q faster-whisper
```

Los modelos Whisper se bajan de Hugging Face la primera vez; el entorno "retiro" tiene esos hosts permitidos. Si la red lo bloquea, pedí acceso a `huggingface.co`, `cdn-lfs.hf.co`, `us.aws.cdn.hf.co`, `cas-bridge.xethub.hf.co`, `cas-server.xethub.hf.co`.

## 1. Conseguir el video

Puede venir subido al chat, de Google Drive (conector) o de un link de descarga. Guardalo en `videos/<nombre>/original.mp4`. Si Zoom dio también un `.m4a`, sirve para transcribir más rápido, pero el corte se hace sobre el `.mp4`.

## 2. Transcribir

Una clase larga en CPU tarda. Hacelo en dos pasadas:

```bash
# pasada rápida de toda la clase, para ubicar el testimonio
python3 .claude/skills/editar-testimonio/scripts/transcribir.py videos/X/original.mp4 --salida videos/X/completa --modelo small
```

Leé `videos/X/completa/transcripcion.txt` (una línea por frase con `[HH:MM:SS.d]`). Ubicá el testimonio y transcribí de nuevo solo esa zona con más precisión (con un margen de ~30 s):

```bash
python3 .claude/skills/editar-testimonio/scripts/transcribir.py videos/X/original.mp4 --salida videos/X/zona --modelo medium --desde 1520 --hasta 1800
```

Los tiempos de salida siguen siendo los del video original.

## 3. Elegir el mejor fragmento

Leé el testimonio entero antes de decidir. Buscá:

- **Gancho en la primera frase**: que arranque con algo fuerte (un antes/después, una emoción, un resultado). Nada de "bueno, eh, ¿se escucha?".
- **Transformación concreta**: cómo estaba antes, qué hizo, qué cambió. Resultados específicos valen más que elogios generales.
- **Se entiende sola**: sin referencias a cosas de la clase ("como dijiste recién", "lo del ejercicio").
- **Duración**: 30–75 s para reel; hasta 90 s si es muy bueno. Podés unir 2–3 tramos de la misma persona para saltear muletillas, interrupciones de la docente o desvíos; cada tramo tiene que terminar en una frase completa.
- **Cierre**: que termine en una frase redonda, no a mitad de idea.

Explicale a la usuaria qué elegiste y por qué (citando las frases y los tiempos), y mencioná una alternativa si había otra buena. Si el material no tiene un testimonio claro, decilo en lugar de forzarlo.

## 4. Encuadre

Sacá un cuadro del momento del testimonio y miralo con Read:

```bash
ffmpeg -v error -ss 1550 -i videos/X/original.mp4 -frames:v 1 videos/X/cuadro.png
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 videos/X/original.mp4
```

- Vista **galería** de Zoom: recortá el cuadro de la persona con `--encuadre x,y,ancho,alto` (píxeles del original).
- Vista **orador**: para vertical, un recorte centrado en la cara (por ejemplo, ancho ≈ alto × 0,8) llena mejor la pantalla.
- Si aparece la pantalla compartida en el tramo, elegí otro tramo o recortá a la cámara.
- Lo que no llena la pantalla se rellena con el mismo video desenfocado.

**Ojo con la vista de orador:** Zoom tarda uno o dos segundos en cambiar de cámara. Mirá un cuadro por segundo de cada tramo y no uses partes donde en pantalla se vea otra persona, en especial la anfitriona. Si la frase vale la pena igual, tapá ese momento con una imagen (`--cubrir`, paso 6) en vez de mostrarla.

## 5. Subtítulos

```bash
python3 .claude/skills/editar-testimonio/scripts/editar.py videos/X/original.mp4 \
  --transcripcion videos/X/zona/transcripcion.json \
  --tramos "25:22.0-26:05.5,26:20-26:48" --solo-subtitulos videos/X/subtitulos.json
```

Los cortes se ajustan solos al borde de la palabra más cercana. Revisá lo que imprime y corregí en `subtitulos.json` el campo `"w"` de las palabras mal transcriptas: nombres propios, nombre del retiro o del programa, tildes, palabras inventadas. No cambies los tiempos.

## 6. Render

```bash
python3 .claude/skills/editar-testimonio/scripts/editar.py videos/X/original.mp4 \
  --transcripcion videos/X/zona/transcripcion.json \
  --tramos "25:22.0-26:05.5,26:20-26:48" --subtitulos videos/X/subtitulos.json \
  --formato vertical --encuadre 960,0,960,1080 --titulo "Lo que vivió Ana en el retiro" \
  --salida videos/X/testimonio-vertical.mp4
```

Estilo por defecto: Montserrat ExtraBold (título en Montserrat Black) en amarillo pastel `#FFE9A0`, con la palabra que se está diciendo en blanco. Las fuentes vienen en `fuentes/` y no hace falta instalarlas.

`--cubrir "imagen.png@MM:SS-MM:SS"` (tiempos del original, se puede repetir) tapa ese momento con una imagen a pantalla completa, con zoom lento y fundido; los subtítulos siguen encima. Para conseguir la imagen: Canva `generate-image` → `create-design` (Instagram Story) con esa imagen → `export-design` en PNG 1080×1920 → bajarla (el host `export-download.canva.com` tiene que estar permitido).

Opciones: `--formato vertical|cuadrado|horizontal`, `--titulo` (opcional, arriba todo el video), `--color "#RRGGBB"`, `--color-resaltado "#RRGGBB"`, `--mayusculas`, `--sin-resaltado` (todo el texto del mismo color), `--sin-borde` (letra limpia, sin contorno ni sombra: ojo que sobre fondos claros se lee menos). El audio se normaliza a volumen de redes (−16 LUFS).

## 6b. Video dentro de una foto (compu, celular)

Si te mandan una foto de la compu para "pegar" el video en la pantalla, armá la versión horizontal y después:

```bash
python3 .claude/skills/editar-testimonio/scripts/pantalla.py foto.jpg videos/X/testimonio-horizontal.mp4 \
  --esquinas "x,y x,y x,y x,y" --salida videos/X/testimonio-compu.mp4
```

Las esquinas van en píxeles de la foto original: arriba-izquierda, arriba-derecha, abajo-derecha, abajo-izquierda. Incluí la barra de tareas: es parte de la pantalla. Sin `--esquinas` intenta detectarlas sola (la zona clara más grande) y las imprime, pero suele cortar la barra de tareas: verificalas con recortes ampliados de cada esquina. El resultado tiene el tamaño de la foto (vertical si la foto es vertical), así que sirve para historias.

## 7. Revisar y entregar

Sacá 3–4 cuadros del resultado, miralos (subtítulos legibles, que no tapen la cara, encuadre correcto) y escuchá mentalmente los cortes: que ninguno quede a mitad de palabra. Después mandá el video con SendUserFile y contá en dos líneas qué tramo elegiste, cuánto dura y qué se puede ajustar (otro tramo, título, formato).

Recordale, solo la primera vez, confirmar que la persona del testimonio está de acuerdo con que se publique.
