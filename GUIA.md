# Guía paso a paso: lo que tienes que hacer tú

Todo se hace en el PC Linux donde están las carpetas de los proyectos juntas (`~/tablero-agente/repos/dhexen__*`) y desde la carpeta de **este repo** (`modelos`):

```sh
cd ~/tablero-agente/repos/dhexen__modelos
git pull          # trae esta rama/PR ya fusionada
python3 --version # cualquier 3.9+ vale; no hay que instalar nada
```

## 1. El fichero de casos de ani-web (texto largo inglés + español verificado)

**Dónde va:** `~/tablero-agente/repos/dhexen__ani-web-arr/validacion/traduccion-en-es.json` (crea la carpeta `validacion`). No me lo mandes: **no lo escribes a mano**; el script `crear_casos.py` lo genera a partir de dos ficheros. 

**De dónde sacar el texto (de mejor a peor):**

1. **Un episodio tuyo con pista de subtítulos oficial en inglés y en español** (hecha por personas, no por IA). Es lo ideal porque es justo el tipo de texto que traduce ani-web. Extraer las pistas:
   ```sh
   ffprobe -v error -show_entries stream=index:stream_tags=language,title -select_streams s ep01.mkv   # ver pistas
   ffmpeg -i ep01.mkv -map 0:s:0 en.srt     # 0:s:0 = primera pista de subtítulos; cambia el número a la inglesa
   ffmpeg -i ep01.mkv -map 0:s:1 es.srt     # y a la española
   ```
   Si los subtítulos son ASS, `ffmpeg` los convierte a `.srt` por la extensión. Debe ser **el mismo vídeo** en las dos pistas.
2. **Charlas TED**: en <https://opus.nlpl.eu> (corpus «TED2020», par `en-es`) se descarga en formato «Moses»: dos ficheros de texto, línea a línea alineados. Traducción humana y limpia, pero no es lenguaje de anime.
3. **Subtítulos de una película** del corpus OpenSubtitles (también en opus.nlpl.eu, par `en-es`): hechos por aficionados, alineación imperfecta.

**No uses** como «verdad» el español que ya genera ani-web (sería medirse contra sí mismo) ni traducciones automáticas.

**Cómo «subirlo» a esa dirección: no se sube nada.** Esa ruta es una carpeta de este mismo PC Linux y el vigía la lee desde ahí; `crear_casos.py` crea la carpeta y el JSON él solo (si omites `--salida`, ya escribe justo en esa ruta). Lo único que puede hacer falta es llevar **al PC** los ficheros de origen (`en.srt`/`es.srt` o los `.txt`), según dónde los tengas:

- **Ya están en este PC** (el episodio, o lo descargado de OPUS): no hay que mover nada, usa su ruta en `--en` y `--es` (arrastrar el fichero a la terminal pega su ruta).
- **Están en otro ordenador de tu red** (p. ej. el Windows): desde ese ordenador, `scp en.srt es.srt dhexen@IP_DEL_PC:~/` (si el PC tiene SSH activado; la IP sale de `hostname -I` en el PC). Luego usa `~/en.srt` y `~/es.srt`.
- **Sin SSH**: pásalos con un pendrive o con Google Drive/Dropbox (descárgalos en el PC) y usa la ruta donde queden, p. ej. `~/Descargas/en.srt`.

Comprueba que están: `ls ~/en.srt ~/es.srt` (o la ruta que uses).

**Generar el JSON:**
```sh
# con subtítulos (se emparejan por tiempo):
python3 crear_casos.py --en ~/en.srt --es ~/es.srt --max 200   # escribe en ani-web-arr/validacion/
# o con dos ficheros de texto con las mismas líneas (TED):
python3 crear_casos.py --en ~/en.txt --es ~/es.txt --max 200
```
Comprueba que existe: `ls -l ../dhexen__ani-web-arr/validacion/`. **Hacer commit en el repo de ani-web es opcional** (el vigía solo necesita el fichero en esa carpeta de este PC); si quieres guardarlo en git: `cd ../dhexen__ani-web-arr && git add validacion && git commit -m "Casos de validación en-es"`.

Qué comprobar: el script dice cuántas parejas descarta y cuántas quedan; abre el JSON y mira ~10 frases al azar. **200 frases** son suficientes y gastan poco cupo (5 peticiones por modelo). Con menos de 50 avisa de que es poco fiable.

## 2. El cron único y las claves

**En qué proyecto:** en este, `modelos`. Es el único cron; recorre todos los proyectos desde aquí.

**Las claves** van en un fichero `.env` dentro de `modelos` (ignorado por git, no se sube):
```sh
cp .env.example .env
nano .env        # rellena OPENROUTER_API_KEY y GROQ_API_KEY
chmod 600 .env
```
Las claves las creas en <https://openrouter.ai/keys> y <https://console.groq.com/keys>. Puedes reutilizar las mismas que ya usa hellotalk (están en su `.env`), pero el cupo gratis se **comparte** con la web.

**Instalar el cron** (lunes a las 07:00; una sola línea en tu crontab):
```sh
./cron/instalar-cron.sh
crontab -l       # debe aparecer: 0 7 * * 1 /…/modelos/cron/vigia-semanal.sh
```
El cron carga `.env`, ejecuta `vigia.py --aplicar` y escribe `informes/ultimo.md` (último informe) e `informes/cron.log`. Para quitarlo: `crontab -e` y borra esa línea. Si el PC está apagado el lunes a esa hora, no corre ese día.

**Antes de fiarte del cron, prueba a mano:**
```sh
set -a; . ./.env; set +a
python3 vigia.py --tarea traduccion-lotes     # simulación: valida modelos (gasta cupo) y muestra qué escribiría
cat informes/ultimo.md
python3 vigia.py --tarea traduccion-lotes --aplicar   # solo cuando el informe te convenza
```
Las pruebas se cachean 5 días: repetirlo enseguida no gasta más.

## 3. hellotalk: no hay que conectar nada

Lo que te pedí antes («conectar `npm run muestra`») **ya no hace falta**: al mirar el repo de hellotalk he visto que ya tiene su propia vigilancia diaria (`npm run vigia`, en GitHub Actions) que mide sobre sus 100 frases congeladas y comparte cupo con la web. Duplicarla desde aquí gastaría ese cupo. Así que en `proyectos.json` la tarea `hellotalk-corrector` está marcada `delegado`: el vigía central la lista en el informe y no toca nada. No tienes que hacer nada con ella.

## 4. Dónde aplica los modelos de ani-web (`traducir_modelos`)

ani-web lee la lista de modelos de traducción del ajuste **`traducir_modelos`** de `~/.ani-web.json` (los ajustes de ese PC; lista separada por comas, ver `server.py`/`traducir.py`). El vigía escribe ahí titular, reserva 1 y reserva 2 y conserva el resto de ajustes. Si el fichero no existe (ani-web nunca se ha ejecutado en ese PC) **no lo crea**.

- Si ani-web lo usas en **otro PC** (p. ej. Windows), el cron de Linux no puede escribir allí: instala este mismo repo y el cron en ese PC, o copia a mano la línea que sale en el informe a su `~/.ani-web.json`.
- Si ese ajuste está vacío, ani-web usa el `BANQUILLO` fijado en `traducir.py`; en cuanto el vigía escriba la lista, manda la lista.
- Para volver atrás, borra la clave `traducir_modelos` de `~/.ani-web.json`.
- No se hace commit de este cambio: el fichero está fuera de cualquier repo.
