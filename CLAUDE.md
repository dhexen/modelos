# modelos

## Tablero de tareas

El estado del proyecto vive en `.board/tasks.yaml`. Es la única fuente de verdad sobre qué está hecho, a medias, pendiente o por revisar.

- Al empezar una sesión, haz `git pull` y lee `.board/tasks.yaml` antes de proponer trabajo.
- Al empezar una tarea, ponla en `status: en_curso`, con commit y push en ese momento.
- Cada tarea lleva `description` y `why`. Al terminar de implementar, ponla en `status: revision`, no en `hecho`.
- Estados válidos: `pendiente`, `en_curso`, `revision`, `hecho`. Actualiza `updated` en cada cambio.

<!-- notas del agente: inicio (las mantiene el agente del tablero) -->
## Notas del agente

Lo aprendido en tareas anteriores de este repo (lo apunta el agente del tablero al acabar cada tarea; si algo está mal, bórralo sin más).

- Los proyectos hermanos viven en ../dhexen__* respecto a este repo; el vigía los lee y escribe por ruta relativa, y su .env real no está en git (solo .env.example).
- En este equipo el Python es 3.14: los tests se lanzan con `python3 -m unittest discover -s tests`.
- Los tests de modelos que escriben en ~/.ani-web.json deben fijar HOME a una carpeta temporal para no tocar los ajustes reales.
- hellotalk tiene su propia vigilancia diaria (npm run vigia, GitHub Actions) con su cupo gratis compartido con la web: no medir sus modelos desde aquí.
<!-- notas del agente: fin -->

<!-- modelos: inicio (lo mantiene el agente del tablero) -->
## Modelos: el más barato que haga bien cada cosa

- **Haiku**: buscar y leer código, resúmenes, cambios mecánicos (textos, renombrar, formato, configuración), actualizar `.board/tasks.yaml`.
- **Sonnet** (por defecto): casi todo lo demás: funciones nuevas, bugs acotados, tests, documentación.
- **Opus**: solo cuando hace falta razonar mucho: diseño o arquitectura, bugs difíciles, refactors grandes, seguridad.
- Subagentes: pasa `model: "haiku"` para explorar o buscar, `"sonnet"` para trabajo delegado normal; no lances subagentes para lo que se resuelve con pocas llamadas.
- En una sesión interactiva no puedes cambiar tu propio modelo: si para la tarea pedida el de la sesión es claramente excesivo (Opus para algo trivial) o se queda corto, dilo en una línea al empezar (se cambia con `/model`).
- El agente del PC Linux elige solo el modelo de cada tarea (lo anota en `agent_model`); un campo `model` en la tarea, puesto desde el tablero, lo fija a mano.
<!-- modelos: fin -->
