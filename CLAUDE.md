# modelos

## Tablero de tareas

El estado del proyecto vive en `.board/tasks.yaml`. Es la única fuente de verdad sobre qué está hecho, a medias, pendiente o por revisar.

- Al empezar una sesión, haz `git pull` y lee `.board/tasks.yaml` antes de proponer trabajo.
- Al empezar una tarea, ponla en `status: en_curso`, con commit y push en ese momento.
- Cada tarea lleva `description` y `why`. Al terminar de implementar, ponla en `status: revision`, no en `hecho`.
- Estados válidos: `pendiente`, `en_curso`, `revision`, `hecho`. Actualiza `updated` en cada cambio.
