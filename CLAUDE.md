# modelos

## Procesos de prueba: nunca los mates por texto

El agente corre como `claude -p "<prompt de la tarea>"`, y esa línea de comandos contiene todo el texto de la tarea (por ejemplo «http.server» o «remote-debugging-port»). Un `pkill -f`, un `pgrep -f` o un `ps | grep … | kill` con esas frases coincide con tu propio proceso: lo matas y sales con código 143/137 (le pasó a T-008 de Musica el 18/12/2026, dos veces).

- Lanza cada servidor o Chrome guardando su PID (`… & echo $! > /tmp/<tarea>-http.pid`) y páralo con `kill "$(cat /tmp/<tarea>-http.pid)"`. Chrome con su propio `--user-data-dir=/tmp/<tarea>-chrome`.
- Si tienes que buscar uno por puerto, `ss -ltnp | grep :8000`, y mata solo ese PID.
- Antes de cualquier `kill`, comprueba que el PID no es `$$`, `$PPID` ni el de `claude`.

## Tablero de tareas

El estado del proyecto vive en `.board/tasks.yaml`. Es la única fuente de verdad sobre qué está hecho, a medias, pendiente o por revisar.

- Al empezar una sesión, haz `git pull` (puede haberse trabajado desde otro PC). No leas `.board/tasks.yaml` entero, que pesa mucho: saca la lista con `grep -nE '^ *- id:|^ {2,4}(title|status):' .board/tasks.yaml` y abre solo el bloque de la tarea que toque. Las tareas hechas hace días están en `.board/hecho.yaml`: búscalas ahí con grep si hacen falta, y cuéntalas al elegir el siguiente `id` libre.
- Al empezar una tarea, ponla en `status: en_curso`, con commit y push en ese momento.
- Cada tarea lleva `description` y `why`. Al terminar de implementar, ponla en `status: revision`, no en `hecho`.
- Estados válidos: `pendiente`, `en_curso`, `revision`, `hecho`. Actualiza `updated` en cada cambio.

<!-- notas del agente: inicio (las mantiene el agente del tablero) -->
## Notas del agente

Lo aprendido en tareas anteriores de este repo (lo apunta el agente del tablero al acabar cada tarea; si algo está mal, bórralo sin más).

- El vigía corre en GitHub Actions (.github/workflows/vigia.yml), NO en el PC Linux: decisión del usuario (06-12-2026). La Action clona los proyectos que toca en proyectos/<nombre> (--base proyectos); en local, por defecto son ../dhexen__*.
- Los casos de validación de texto viven en validacion/ de este repo, no en el proyecto.
- En este equipo el Python es 3.14: los tests se lanzan con `python3 -m unittest discover -s tests`.
- Modelo «pull» (decisión del usuario, 06-12-2026): el vigía NO escribe en otros repos; publica elegidos.json en este repo (público) y cada proyecto lo lee. hellotalk/src/lib/traductor.ts (modelosVigentes) es el ejemplo. Solo entran los proyectos que lo necesitan, y cada tarea tiene su tipo de IA (entrada/salida) y su propia prueba.
- OpenRouter da 50 peticiones al día para toda la cuenta: no gastar peticiones reales en pruebas si un falso sirve.
- Todo se mide desde aquí (decisión del usuario, 06-12-2026, T-002): las pruebas de tipo comando ejecutan el código del proyecto (hellotalk scripts/medir.mjs, Grimorio scripts/medir-tacticas.mjs) descargado por preparar.py con PROYECTOS_TOKEN. Los registros de la Action son públicos: un comando solo puede sacar su línea JSON con la nota; nunca frases de alumnos (hellotalk) ni texto de libros (Grimorio).
- Presupuesto diario por proveedor en proyectos.json (presupuesto + cupo por tarea): las claves son las de las webs. Las vigías propias de hellotalk (vigia.yml) y del Grimorio (vigia-tacticas.yml) siguen activas hasta que el central publique sus tareas; luego se apagan.
- El vigía no tiene lista de japonés en ani-web aún: el buzón de hellotalk ya admite origen «ja» (traduccion-ja-es), pero ani-web no detecta ni descarga subtítulos japoneses (tarea en su tablero).
<!-- notas del agente: fin -->

<!-- modelos: inicio (lo mantiene el agente del tablero) -->
## Modelos: el más barato que haga bien cada cosa

- **Haiku**: buscar y leer código, resúmenes, cambios mecánicos (textos, renombrar, formato, configuración), actualizar `.board/tasks.yaml`.
- **Sonnet** (por defecto): casi todo lo demás: funciones nuevas, bugs acotados, tests, documentación.
- **Opus**: solo cuando hace falta razonar mucho: diseño o arquitectura, bugs difíciles, refactors grandes, seguridad.
- Subagentes: pasa `model: "haiku"` para explorar o buscar, `"sonnet"` para trabajo delegado normal; no lances subagentes para lo que se resuelve con pocas llamadas.
- En una sesión interactiva no puedes cambiar tu propio modelo: si para la tarea pedida el de la sesión es claramente excesivo (Opus para algo trivial) o se queda corto, dilo en una línea al empezar (se cambia con `/model`).
- El agente del PC Linux trabaja como una sesión de VS Code, con el `model` del `.claude/settings.json` del proyecto (si no tiene, `opusplan`: Opus planifica y Sonnet ejecuta); un campo `model` en la tarea, puesto desde el tablero, fija otro.

## Mandar una tarea al PC sin el tablero web

- Poner una tarea en `en_curso` sin el campo `agent` significa que la haces tú en esta sesión: el PC no la toca.
- Para que la haga el agente del PC: `status: en_curso` y `agent: cola` en `.board/tasks.yaml`, commit y push a la rama por defecto. Después despierta al portátil (se apaga cuando no tiene trabajo y solo el tablero web avisa solo): `python3 <clon local de dhexen/tablero>/despertador-nas/despertar.py` (en Windows, `python`). Si no hay clon a mano, haz `git clone --depth 1 https://github.com/dhexen/tablero.git` en una carpeta temporal y lánzalo desde ahí. Si falla, dilo: la tarea esperará hasta que el portátil se encienda por otro motivo.
<!-- modelos: fin -->
