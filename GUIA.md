# Guía: lo que tienes que hacer tú

El vigía corre en GitHub Actions, en este repo (`dhexen/modelos`), cada lunes a las 06:11 UTC. No hace falta ningún PC encendido.

## 1. Las frases de prueba

**Ya están hechas.** `validacion/traduccion-en-es.json` tiene 200 frases de 5 charlas TED con su traducción humana al español (corpus TED2020 de opus.nlpl.eu, en bloques de 40 frases seguidas para que tengan contexto). No hay que hacer nada.

Si algún día quieres probar con subtítulos de anime de verdad (un episodio con pistas oficiales en inglés y en español), se rehacen con `crear_casos.py`:
```sh
ffmpeg -i ep01.mkv -map 0:s:0 en.srt     # la pista inglesa (mira cuál es con ffprobe)
ffmpeg -i ep01.mkv -map 0:s:1 es.srt     # la española
python3 crear_casos.py --en en.srt --es es.srt --max 200 --salida validacion/traduccion-en-es.json
```

## 2. Los secretos del repo

En GitHub: **dhexen/modelos → Settings → Secrets and variables → Actions → New repository secret**.

| Secreto | De dónde sale | Si falta |
|---|---|---|
| `OPENROUTER_API_KEY` | <https://openrouter.ai/keys> (o la misma que hellotalk) | No se prueba nada de OpenRouter |
| `GROQ_API_KEY` | <https://console.groq.com/keys> (o la misma que hellotalk) | No se ve ni se prueba nada de Groq |
| `HELLOTALK_TOKEN` | El token del punto 3 | Solo informe: no se cambia nada |
| `GMAIL_USER`, `GMAIL_APP_PASSWORD` | Los mismos que tiene hellotalk en sus secretos | El informe sale solo en la Action |

Con las mismas claves que hellotalk, el cupo gratis se comparte con la web. Una tirada gasta como mucho 18 de las 50 peticiones diarias de OpenRouter, y solo los lunes.

## 3. El token para escribir en hellotalk

La Action necesita permiso para hacer commit en `dhexen/hellotalk`. El token automático de GitHub solo vale para este repo, así que hay que crear uno:

1. <https://github.com/settings/personal-access-tokens/new> (fine-grained token).
2. Nombre: `vigia-modelos`. Caducidad: la que quieras (al caducar, el vigía avisa por correo de que no puede hacer push).
3. **Repository access → Only select repositories → `dhexen/hellotalk`**.
4. **Permissions → Repository permissions → Contents: Read and write**. Nada más.
5. Copia el token y guárdalo como secreto `HELLOTALK_TOKEN` en `dhexen/modelos`.

## 4. Comprobar `ANI_WEB_MODELOS` en Vercel

El vigía cambia la lista `POR_DEFECTO` del código de hellotalk. Si en Vercel (proyecto hellotalk → Settings → Environment Variables) hay una variable **`ANI_WEB_MODELOS`**, manda ella y el cambio del vigía no se nota. Si existe, bórrala.

## 5. Primera prueba a mano

**Actions → «Vigía de modelos» → Run workflow**:
- Con **«Aplicar» desmarcado**: solo prueba los modelos y deja el informe en el resumen de la ejecución. Hazlo así la primera vez.
- Con «Aplicar» marcado (lo que hace cada lunes): si 3 modelos aprueban, cambia `POR_DEFECTO` en hellotalk, hace push y te manda el correo.

En el informe, cada modelo probado sale con su similitud, los segundos por lote y ✔ o ✘. Para volver atrás un cambio, revierte el commit «Vigía de modelos: …» en hellotalk.
