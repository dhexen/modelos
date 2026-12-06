# modelos
Vigía común de modelos de IA gratuitos para todos mis proyectos.

- `inventario.py`: recorre los proyectos hermanos (`../dhexen__*`) y apunta en `inventario.json` dónde se usan modelos y con qué proveedor. Solo lee.
- `proyectos.json`: a mano. Qué tarea hace la IA en cada proyecto, qué perfil de ranking usa (`precision`, `traduccion`), qué modelos excluir y qué fichero reescribir (`destinos`; vacío = solo informe).
- `vigia.py`: baja los catálogos (OpenRouter sin clave; Groq si hay `GROQ_API_KEY`), se queda con los gratuitos de texto, los puntúa (tamaño por el nombre, novedad, contexto, razonamiento) y elige **titular + 2 reservas** por tarea, de proveedores distintos si puede. Sin argumentos solo informa (`informes/ultimo.md`); con `--aplicar` reescribe los destinos y deja un **commit local** en cada proyecto (nunca push).
- `cron/vigia-semanal.sh`: para el cron (`0 7 * * 1 /ruta/modelos/cron/vigia-semanal.sh`).

## Un cron, cada proyecto con su prueba
Un solo cron recorre todas las tareas de `proyectos.json`; cada tarea tiene lo suyo: candidatos (`candidatos.fijos` + los mejores del ranking, hasta `max_evaluar`), su `validacion`, su titular + reservas y sus destinos. `--tarea ID` ejecuta una sola.

`validacion.tipo`:
- `texto_referencia` (ani-web; se crea con `crear_casos.py`): un texto largo origen + referencia en `validacion/*.json` del proyecto (`[{"entrada","esperado"}]`, ver `validacion/ejemplo-formato.json`). Aprobado = **cobertura 100 %** (vuelven todas las líneas) y similitud >= `minimo_similitud`; `minimo_exacto` sube la exigencia hasta coincidencia literal. Exigir 100 % literal en una traducción suele dejar a todos fuera (hay varias traducciones buenas), por eso el defecto es cobertura total + similitud.
- `comando`: reutiliza el banco de pruebas de un proyecto; la última línea de stdout debe ser `{"puntuacion":0..1,"aprobado":bool}`. Ahora ninguna tarea lo usa (hellotalk está `delegado` a su propio `npm run vigia`).

Solo aprueban y entran en el top los modelos que pasan; si hay menos de `min_aplicar` (3) no se toca el proyecto. Si la tarea declara prueba pero faltan sus casos, **no se aplica nada** (solo informe). Validar necesita `OPENROUTER_API_KEY` / `GROQ_API_KEY` en el entorno del cron; los resultados se cachean 5 días en `resultados/`.

Qué debes hacer tú, paso a paso: **[GUIA.md](GUIA.md)**.

Tests: `python3 -m unittest discover -s tests`.

Límites conocidos: Gemini no tiene catálogo gratuito consultable sin clave, así que no entra. Los modelos fijados en código (`traducir.py`, `grader.ts`, `gemini-fetch.ts`) no se reescriben solos. El ranking es heurístico: revisar el informe antes de fiarse, sobre todo con modelos nuevos de tamaño desconocido.
