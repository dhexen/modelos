# Guía: lo que tienes que hacer tú

El vigía corre en GitHub Actions, en este repo (`dhexen/modelos`), cada día a las 06:11 UTC. No hace falta ningún PC encendido. El repo ya es público y tiene `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GMAIL_USER` y `GMAIL_APP_PASSWORD`.

## 1. Secretos nuevos

**dhexen/modelos → Settings → Secrets and variables → Actions → New repository secret**:

| Secreto | Qué poner | Si falta |
|---|---|---|
| `GEMINI_API_KEY` | La de hellotalk en Vercel (o una nueva de <https://aistudio.google.com/apikey>) | No se prueba nada de Gemini (explicador y parte del corrector) |
| `PROYECTOS_TOKEN` | Un token *fine-grained* nuevo (abajo) | No se descarga hellotalk ni el Grimorio: sus tareas salen «no se puede probar» |
| `HELLOTALK_SUPABASE_URL` | `NEXT_PUBLIC_SUPABASE_URL` de hellotalk en Vercel | Sin corrector ni explicador |
| `HELLOTALK_SUPABASE_SERVICE_ROLE_KEY` | `SUPABASE_SERVICE_ROLE_KEY` de hellotalk (Supabase → Project Settings → API → `service_role`) | Igual |
| `GRIMORIO_DB_URL` | `DB_URL` del Grimorio (el mismo secreto que tiene su repo) | Sin `grimorio-ia` |
| `GRIMORIO_DB_AUTH_TOKEN` | El token de Turso **de escritura** (`DB_AUTH_TOKEN_ESCRITURA` del Grimorio; en `dragonlance-cloud/.env.escritura`) | Igual |

**El token de los proyectos**: GitHub → tu foto → Settings → Developer settings → Personal access tokens → **Fine-grained tokens → Generate new token**. Repository access: **Only select repositories** → `hellotalk` y `grimorio-del-master`. Permissions → Repository permissions → **Contents: Read-only** (nada más). Caducidad: un año, y apúntate renovarlo.

¿Por qué es seguro con el repo público? La Action ejecuta la prueba de cada proyecto con su código y su base, pero de lo que saca solo enseña la nota. Ni las frases de los alumnos ni el contenido de los libros del Grimorio salen en los registros.

## 2. Vercel (hellotalk)

Con estas variables puestas a mano, la lista del vigía no se usa (mandan ellas). Bórralas si las tienes:

- `GEMINI_MODEL`: corrector y explicador.
- `CORRECTOR_SUPLENTES`: corrector.
- `ANI_WEB_MODELOS`: el buzón que traduce ani-web.

Mientras el vigía no haya publicado una tarea, cada sitio sigue con su lista de siempre: borrarlas no rompe nada.

## 3. Grimorio

El cambio que hace que el Grimorio lea la lista del vigía está en la rama `vigia-central` y aún no ha llegado a `master`, que es la que despliega Render. Hasta entonces el vigía dice «no se puede probar» en `grimorio-ia` y no gasta nada. Para apagarlo en Render sin tocar código: `VIGIA_URL=off`.

## 4. Primera prueba a mano

**Actions → «Vigía de modelos» → Run workflow**: con «Publicar» desmarcado, solo prueba y deja el informe en el resumen. Con «tarea» puedes lanzar solo una (por ejemplo `grimorio-ia`).

La primera semana verás «… midiendo 37/100» en el corrector y el Grimorio: van a trozos con el presupuesto de cada día y publican cuando 3 modelos acaban y aprueban.

## 5. Después: apagar las vigías viejas

Cuando el vigía central haya publicado `hellotalk-corrector` y `grimorio-ia`, se quitan los `schedule` de `hellotalk/.github/workflows/vigia.yml` y `grimorio-del-master/.github/workflows/vigia-tacticas.yml`. Hasta entonces conviven: las tres gastan de las mismas claves, y por eso el presupuesto de aquí es bajo.

Para volver atrás: edita o revierte `elegidos.json` en GitHub, o pon a mano las variables del punto 2.

## Casos de prueba propios (opcional)

Las frases de traducción son de charlas TED (`validacion/LEEME.md`). Para probar con subtítulos de anime de verdad, saca las dos pistas de un episodio y rehaz el fichero:
```sh
ffmpeg -i ep01.mkv -map 0:s:0 en.srt     # la pista inglesa (mira cuál es con ffprobe)
ffmpeg -i ep01.mkv -map 0:s:1 es.srt     # la española
python3 crear_casos.py --en en.srt --es es.srt --max 200 --salida validacion/traduccion-en-es.json
```
