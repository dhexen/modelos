# modelos
Vigía común de modelos de IA gratuitos. Cada lunes, una **GitHub Action** de este repo prueba los modelos con la prueba de cada proyecto y publica los elegidos en **[elegidos.json](elegidos.json)**. Los proyectos leen ese fichero por su cuenta. Este repo no escribe en ningún otro y no necesita tokens de otros proyectos.

```
https://raw.githubusercontent.com/dhexen/modelos/main/elegidos.json
```

## Cómo funciona

1. `proyectos.json` dice qué tareas vigilar. **Solo están los proyectos que lo necesitan.**
2. Para cada tarea, `vigia.py`:
   - toma del catálogo gratuito (OpenRouter, y Groq si hay clave) solo los modelos del **tipo de IA** que pide la tarea (`entrada` / `salida`);
   - prueba los fijos y los mejores del ranking, hasta `max_evaluar`, con **la prueba de esa tarea** (`validacion`);
   - si aprueban al menos `min_publicar` (3), publica titular + 2 reservas por nota. Si no, **se queda la lista anterior**.
3. La Action hace commit de `elegidos.json` si ha cambiado y te avisa por correo si cambia algo o hay avisos.
4. Cada proyecto lee su tarea de `elegidos.json`. Si no puede leerla, usa su lista de siempre.

```json
{"tareas": {"traduccion-lotes": {"proyecto": "dhexen__ani-web-arr", "modelos": ["titular", "reserva 1", "reserva 2"],
                                 "probado": "2026-12-07", "notas": {"titular": 0.88}}}}
```

## Tareas de hoy

| Tarea | Tipo | Prueba | Quién lo lee |
|---|---|---|---|
| `traduccion-lotes` | texto → texto | 200 frases TED, similitud ≥ 0,65 y ≤ 45 s por lote de 80 | hellotalk `src/lib/traductor.ts` (el buzón que traduce ani-web), cada hora |
| `hellotalk-corrector` | texto → texto | `delegado`: tiene su propia vigía diaria | — |
| `kanji-srs-gemini` | texto → texto | ninguna: solo informe | — |

## Añadir una tarea

Una entrada en `proyectos.json` (los comentarios son explicación, no van en el JSON):

```jsonc
{
  "id": "mi-tarea",
  "proyecto": "dhexen__mi-proyecto",
  "descripcion": "Qué hace la IA allí.",
  "entrada": ["text"],            // lo que recibe el modelo: text, image, audio…
  "salida": ["text"],             // lo que tiene que devolver (["image"] para generar imágenes)
  "perfil": "general",            // a quién probar primero: general, precision, traduccion
  "excluir": ["lite"],            // trozos de id que no valen
  "candidatos": {"fijos": ["el/actual"], "max_evaluar": 6},
  "validacion": { },              // cómo se prueba y contra qué se mide (abajo)
  "min_publicar": 3
}
```

Cada tarea mide a su manera (`validacion.tipo`):
- **`texto_referencia`**: frases de entrada con su respuesta buena en `validacion/*.json` de este repo (`[{"entrada","esperado"}]`, se crean con `crear_casos.py`). Aprueba quien devuelve todas las líneas con similitud ≥ `minimo_similitud` y, si se pide, sin pasar de `max_segundos_lote`. Sirve para traducir o corregir texto.
- **`comando`**: para todo lo demás (imágenes, JSON con formato, otra métrica). Ejecuta el banco de pruebas del propio proyecto con `{modelo}` y `{proveedor}` sustituidos, y su última línea de salida debe ser `{"puntuacion": 0..1, "aprobado": true|false}`. El % de acierto lo calcula el proyecto como quiera. La Action tendrá que traer ese proyecto (un paso de checkout) antes de vigilar.

Sin `validacion`, la tarea sale en el informe pero nunca se publica.

Luego, en el proyecto: leer `tareas["mi-tarea"].modelos` de la URL de arriba, con caché y con su lista de siempre si falla. hellotalk (`modelosVigentes` en `src/lib/traductor.ts`) sirve de ejemplo.

## Ficheros

- `vigia.py`: catálogos, ranking, pruebas y publicación. `python3 vigia.py` solo informa; `--publicar` escribe `elegidos.json`; `--tarea ID` hace solo esa.
- `validar.py`: los dos tipos de prueba, con caché de 5 días en `resultados/`.
- `crear_casos.py`: casos de texto a partir de dos `.srt` o dos textos alineados.
- `inventario.py` / `inventario.json`: dónde se usa IA en cada proyecto (solo lee; se lanza a mano).
- Tests: `python3 -m unittest discover -s tests` (también corren en la Action).

Cupos: OpenRouter da 50 peticiones al día para toda la cuenta, compartidas con las webs. Con lotes de 80, cada modelo de `traduccion-lotes` son 3 peticiones, así que una tirada gasta como mucho 18.

Qué tienes que hacer tú para ponerlo en marcha: **[GUIA.md](GUIA.md)**.
