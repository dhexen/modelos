# modelos
Vigía común de modelos de IA gratuitos para todos mis proyectos.

- `inventario.py`: recorre los proyectos hermanos (`../dhexen__*`) y apunta en `inventario.json` dónde se usan modelos y con qué proveedor. Solo lee.
- `proyectos.json`: a mano. Qué tarea hace la IA en cada proyecto, qué perfil de ranking usa (`precision`, `traduccion`), qué modelos excluir y qué fichero reescribir (`destinos`; vacío = solo informe).
- `vigia.py`: baja los catálogos (OpenRouter sin clave; Groq si hay `GROQ_API_KEY`), se queda con los gratuitos de texto, los puntúa (tamaño por el nombre, novedad, contexto, razonamiento) y elige **titular + 2 reservas** por tarea, de proveedores distintos si puede. Sin argumentos solo informa (`informes/ultimo.md`); con `--aplicar` reescribe los destinos y deja un **commit local** en cada proyecto (nunca push).
- `cron/vigia-semanal.sh`: para el cron (`0 7 * * 1 /ruta/modelos/cron/vigia-semanal.sh`).

Tests: `python3 -m unittest discover -s tests`.

Límites conocidos: Gemini no tiene catálogo gratuito consultable sin clave, así que no entra. Los modelos fijados en código (`traducir.py`, `grader.ts`, `gemini-fetch.ts`) no se reescriben solos. El ranking es heurístico: revisar el informe antes de fiarse, sobre todo con modelos nuevos de tamaño desconocido.
