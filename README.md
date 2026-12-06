# modelos
Vigía común de modelos de IA gratuitos para todos mis proyectos. Corre cada lunes en una **GitHub Action** de este repo (`.github/workflows/vigia.yml`), como la vigía de hellotalk.

- `inventario.py`: recorre los proyectos hermanos (`../dhexen__*`) y apunta en `inventario.json` dónde se usan modelos y con qué proveedor. Solo lee; se lanza a mano.
- `proyectos.json`: a mano. Qué tarea hace la IA en cada proyecto, qué perfil de ranking usa (`precision`, `traduccion`), qué modelos excluir, cómo se prueba y qué fichero reescribir (`destinos`; vacío = solo informe).
- `vigia.py`: baja los catálogos (OpenRouter sin clave; Groq si hay `GROQ_API_KEY`), se queda con los gratuitos de texto, los prueba con la tarea de cada proyecto y elige **titular + 2 reservas** entre los que aprueban. Sin argumentos solo informa (`informes/ultimo.md`); con `--aplicar` reescribe los destinos y hace commit en cada proyecto tocado; `--push` lo sube y `--correo` manda el informe por Gmail si cambia algo o hay avisos.
- `validacion/traduccion-en-es.json`: 200 frases de 5 charlas TED (corpus TED2020 de OPUS, traducción humana) en bloques de 40 seguidas. Con ellas se prueba quién traduce los subtítulos de ani-web. Se pueden rehacer con `crear_casos.py` (acepta `.srt` o texto línea a línea).

## Qué hace hoy

| Tarea | Proyecto | Qué hace el vigía |
|---|---|---|
| `traduccion-lotes` | ani-web (vía el buzón de hellotalk) | Prueba hasta 6 modelos con las frases TED y, si 3 aprueban, reescribe `POR_DEFECTO` en `hellotalk/src/lib/traductor.ts` con commit directo en main. Vercel vuelve a publicar solo. |
| `hellotalk-corrector` | hellotalk | Nada: `delegado` a su propia vigía diaria. |
| `kanji-srs-gemini` | kanji-srs | Solo informe (el modelo está en el código). |

## Cada tarea con su prueba
`validacion.tipo`:
- `texto_referencia`: los casos viven en `validacion/` de **este** repo (`[{"entrada","esperado"}]`). Se mandan en lotes de `lote` frases (80, como ani-web) y aprueba quien devuelve **todas** las líneas, con similitud >= `minimo_similitud` frente a la referencia y sin pasar de `max_segundos_lote` de media por lote. Dos traducciones buenas no coinciden letra a letra: una traducción cuidada da ~0,77 frente a la TED, así que el mínimo es 0,65.
- `comando`: reutiliza el banco de pruebas de un proyecto; la última línea de stdout debe ser `{"puntuacion":0..1,"aprobado":bool}`. Ahora ninguna tarea lo usa.

Si aprueban menos de `min_aplicar` (3), no se toca el proyecto.

Cupos: OpenRouter da 50 peticiones al día para toda la cuenta, compartidas con las webs. Cada modelo probado son 3 peticiones, así que una tirada gasta como mucho 18.

Cómo ponerlo en marcha (secretos, token y primera prueba): **[GUIA.md](GUIA.md)**.

Tests: `python3 -m unittest discover -s tests` (también corren en la Action antes de vigilar).

Límites conocidos: Gemini no tiene catálogo gratuito consultable sin clave, así que no entra. `ani-web-arr/traducir.py` (BANQUILLO, solo con claves propias en Ajustes) y `kanji-srs` no se reescriben solos. El ranking previo es heurístico; lo que manda es la prueba.
