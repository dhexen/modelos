# Guía: lo que tienes que hacer tú

El vigía corre en GitHub Actions, en este repo (`dhexen/modelos`), cada lunes a las 06:11 UTC. No hace falta ningún PC encendido.

## 1. Los secretos del repo

**dhexen/modelos → Settings → Secrets and variables → Actions → New repository secret**:

| Secreto | Qué poner | Si falta |
|---|---|---|
| `OPENROUTER_API_KEY` | La clave de `dragonlance-cloud/.env.escritura` o una nueva de <https://openrouter.ai/keys> | No se prueba nada de OpenRouter |
| `GROQ_API_KEY` | Tu clave de <https://console.groq.com/keys> | No se ve ni se prueba nada de Groq (incluido `gpt-oss-120b`, el titular de hoy) |
| `GMAIL_USER` | Tu dirección de Gmail completa | Sin correo: el informe queda en la Action |
| `GMAIL_APP_PASSWORD` | Una contraseña de aplicación nueva de <https://myaccount.google.com/apppasswords>, las 16 letras sin espacios | Igual |

Con las mismas claves que hellotalk, el cupo gratis se comparte con la web. Una tirada gasta como mucho 18 de las 50 peticiones diarias de OpenRouter, y solo los lunes.

## 2. Hacer público este repo

Los proyectos leen `elegidos.json` sin clave, así que el repo tiene que ser público: **Settings → General → Danger Zone → Change repository visibility → Public**.

Qué se verá: el código del vigía, los nombres de modelos, las frases TED y los nombres de ficheros de tus proyectos en `inventario.json`. **No hay claves**: van como secretos, y he revisado el historial.

## 3. Fusionar el PR

Fusiona el [PR #1](https://github.com/dhexen/modelos/pull/1) para que la Action y `elegidos.json` estén en `main`.

## 4. Primera prueba a mano

**Actions → «Vigía de modelos» → Run workflow**:
- Con **«Publicar» desmarcado**: solo prueba y deja el informe en el resumen de la ejecución. Hazlo así la primera vez.
- Con «Publicar» marcado (lo que hace cada lunes): si 3 modelos aprueban, actualiza `elegidos.json`. hellotalk lo nota en menos de una hora, sin volver a publicar la web.

## 5. Vercel

Si en hellotalk (Settings → Environment Variables) existe **`ANI_WEB_MODELOS`**, manda ella y la lista del vigía no se usa. Si existe y no la quieres, bórrala.

Para volver atrás: edita o revierte `elegidos.json` en GitHub. Para desconectar hellotalk del vigía del todo, pon `ANI_WEB_MODELOS` en Vercel.

## Casos de prueba propios (opcional)

Las frases de `traduccion-lotes` son 200 de charlas TED (`validacion/LEEME.md`). Para probar con subtítulos de anime de verdad, saca las dos pistas de un episodio y rehaz el fichero:
```sh
ffmpeg -i ep01.mkv -map 0:s:0 en.srt     # la pista inglesa (mira cuál es con ffprobe)
ffmpeg -i ep01.mkv -map 0:s:1 es.srt     # la española
python3 crear_casos.py --en en.srt --es es.srt --max 200 --salida validacion/traduccion-en-es.json
```
