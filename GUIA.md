# Guía: lo que tienes que hacer tú

El vigía corre en GitHub Actions, en este repo (`dhexen/modelos`), cada día a las 06:11 UTC. No hace falta ningún PC encendido. El repo ya es público y tiene `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GMAIL_USER` y `GMAIL_APP_PASSWORD`.

## 1. Secretos nuevos

**[dhexen/modelos → Settings → Secrets and variables → Actions](https://github.com/dhexen/modelos/settings/secrets/actions) → New repository secret**. No pegues claves en el código, PR, chat ni correo; el valor se introduce directamente en GitHub Secrets:

| Secreto | Qué poner | Si falta |
|---|---|---|
| `GEMINI_API_KEY` | Una clave de pruebas con cuota gratuita de <https://aistudio.google.com/apikey> (o la de hellotalk si decides compartir su cuota) | No se prueba nada de Gemini (explicador y parte del corrector) |
| `PROYECTOS_TOKEN` | Un token *fine-grained* nuevo (abajo) | No se descarga hellotalk ni el Grimorio: sus tareas salen «no se puede probar» |
| `HELLOTALK_SUPABASE_URL` | `NEXT_PUBLIC_SUPABASE_URL` de hellotalk en Vercel | Sin corrector ni explicador |
| `HELLOTALK_SUPABASE_SERVICE_ROLE_KEY` | `SUPABASE_SERVICE_ROLE_KEY` de hellotalk (Supabase → Project Settings → API → `service_role`) | Igual |
| `GRIMORIO_DB_URL` | `DB_URL` del Grimorio (el mismo secreto que tiene su repo) | Sin `grimorio-ia` |
| `GRIMORIO_DB_AUTH_TOKEN` | El token de Turso **de escritura** (`DB_AUTH_TOKEN_ESCRITURA` del Grimorio; en `dragonlance-cloud/.env.escritura`) | Igual |

**El token de los proyectos**: [GitHub → Fine-grained tokens → Generate new token](https://github.com/settings/personal-access-tokens/new). Repository access: **Only select repositories** → `hellotalk` (añade `grimorio-del-master` cuando tenga su adaptador). Permissions → Repository permissions → **Contents: Read-only** (nada más). Pon una caducidad que puedas renovar.

**Atención a las claves de la base:** `service_role` de Supabase y el token de escritura de Turso son privilegiados. La Action debe publicar solo métricas, nunca frases ni libros. Prefiere una base de pruebas aislada con la muestra y permisos acotados si está disponible; no añadas un token de producción que no se necesite. No des acceso de escritura al token de GitHub.

## 2. Vercel (hellotalk)

Con estas variables puestas a mano, la lista del vigía no se usa (mandan ellas). Bórralas si las tienes:

- `GEMINI_MODEL`: corrector y explicador.
- `CORRECTOR_SUPLENTES`: corrector.
- `ANI_WEB_MODELOS`: el buzón que traduce ani-web.

Mientras el vigía no haya publicado una tarea, cada sitio sigue con su lista de siempre: borrarlas no rompe nada.

## 3. Grimorio

El cambio que haría que el Grimorio lea la lista del vigía se había preparado en `vigia-central`, pero a 28-12-2026 esa rama no está disponible y `master` aún no contiene `scripts/medir-tacticas.mjs` ni el lector de `elegidos.json`. La vigía propia `scripts/vigia-tacticas.mjs` sigue activa y escribe sus resultados en su base: no es un sustituto directo del comando central. Mantén su flujo actual y no añadas `GRIMORIO_DB_AUTH_TOKEN` al repositorio público hasta tener el adaptador y poder verificar que se necesitan esos permisos y que no publica datos privados. No se gasta cupo en esta tarea mientras el adaptador falte.

## 4. Primera prueba a mano

**Actions → «Vigía de modelos» → Run workflow**: con «Publicar» desmarcado, solo prueba y deja el informe en el resumen. Con «tarea» puedes lanzar solo una (por ejemplo `grimorio-ia`).

La primera semana verás «… midiendo 37/100» en el corrector y el Grimorio: van a trozos con el presupuesto de cada día y publican cuando 3 modelos acaban y aprueban. Un HTTP 429 significa que no se ha podido evaluar al candidato; se vuelve a intentar otro día, sin bajarle la nota ni relajar los criterios. El explicador conserva su mínimo de 2 aprobados.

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
