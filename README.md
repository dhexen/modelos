# modelos
Vigía común de modelos de IA gratuitos. Cada día, una **GitHub Action** de este repo prueba los modelos con la prueba de cada proyecto y publica los elegidos en **[elegidos.json](elegidos.json)**. Los proyectos leen ese fichero por su cuenta. Este repo no escribe en ningún otro; para las pruebas que necesitan el código de un proyecto, lo descarga con un token de solo lectura.

```
https://raw.githubusercontent.com/dhexen/modelos/main/elegidos.json
```

## Cómo funciona

1. `proyectos.json` dice qué tareas vigilar. **Solo están los proyectos que lo necesitan.**
2. Para cada tarea, `vigia.py`:
   - toma del catálogo gratuito (OpenRouter, Groq y Gemini, los que tengan clave) solo los modelos del **tipo de IA** que pide la tarea (`entrada` / `salida`);
   - prueba los fijos y los mejores del ranking, hasta `max_evaluar`, con **la prueba de esa tarea** (`validacion`), sin pasar del presupuesto del día;
   - si aprueban al menos `min_publicar` (3), publica titular + 2 reservas por nota. Si no, **se queda la lista anterior**.
3. La Action hace commit de `elegidos.json` y de lo medido (`resultados/cache.json`) si ha cambiado y te avisa por correo si cambia algo o hay avisos.
4. Cada proyecto lee su tarea de `elegidos.json`. Si no puede leerla, usa su lista de siempre.

```json
{"tareas": {"traduccion-lotes": {"proyecto": "dhexen__ani-web-arr", "modelos": ["titular", "reserva 1", "reserva 2"],
                                 "probado": "2026-12-07", "notas": {"titular": 0.88}}}}
```

## Tareas de hoy

| Tarea | Proveedores | Prueba | Quién lo lee |
|---|---|---|---|
| `hellotalk-corrector` | Gemini, Groq | comando de hellotalk: sus 100 frases congeladas; nota = 1 − falsos positivos | hellotalk `src/lib/grader.ts` |
| `hellotalk-explicador` | Gemini | comando de hellotalk: 6 gramáticas con explicación investigada, juez de Groq | hellotalk `src/lib/explainer.ts` |
| `traduccion-lotes` | OpenRouter, Groq | 200 frases TED inglés→español, similitud ≥ 0,65 y ≤ 45 s por lote de 80 | hellotalk `src/lib/traductor.ts` (el buzón de ani-web), inglés |
| `traduccion-ja-es` | OpenRouter, Groq | igual, con 200 frases TED japonés→español | el mismo buzón, con origen `ja` |
| `grimorio-ia` | OpenRouter, Groq | comando del Grimorio: plan táctico de 12 encuentros reales, 60 % automática + 40 % jueces | Grimorio `src/lib/ia.js` (todos sus usos de IA) |
| `kanji-srs-gemini` | — | ninguna: solo informe | — |

Cada tarea mide a su manera y contra lo suyo; lo único común es la forma de publicar.

## Presupuesto

Las claves son las de las webs, así que el vigía gasta poco y cada día: `presupuesto` en `proyectos.json` (peticiones al día por proveedor, para todo) y `cupo` en cada tarea (su tope). Lo que no cabe se mide otro día: las pruebas de comando retoman donde lo dejaron, y lo ya medido no se repite hasta pasados los `remedir_dias` de la tarea.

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
- **`comando`**: para todo lo demás (imágenes, JSON con formato, datos privados, otra métrica). Ejecuta el banco de pruebas del propio proyecto, con `{modelo}` y `{proveedor}` sustituidos, en `proyectos/<proyecto>`. Su última línea de salida debe ser `{"puntuacion": 0..1, "aprobado": bool, "completo": bool, "progreso": "3/12", "gastadas": {"groq": 6}}`. El % de acierto lo calcula el proyecto como quiera. Recibe lo que puede gastar en `VIGIA_CUPO_<PROVEEDOR>`, y `env` renombra secretos (`{"DB_URL": "GRIMORIO_DB_URL"}`). El proyecto va en `repos` (repo de GitHub, rama y cómo instalarlo) y `preparar.py` lo descarga. **Los registros son públicos**: de su salida solo se enseña esa línea, y si falla, el código y el final de la última línea de error. El comando no debe sacar datos privados ni en esa línea.

Sin `validacion`, la tarea sale en el informe pero nunca se publica.

Luego, en el proyecto: leer `tareas["mi-tarea"].modelos` de la URL de arriba, con caché y con su lista de siempre si falla. hellotalk (`modelosVigentes` en `src/lib/traductor.ts`) sirve de ejemplo.

## Ficheros

- `vigia.py`: catálogos, ranking, pruebas y publicación. `python3 vigia.py` solo informa; `--publicar` escribe `elegidos.json`; `--tarea ID` hace solo esa.
- `validar.py`: los dos tipos de prueba, con caché en `resultados/cache.json` (se sube al repo).
- `preparar.py`: descarga e instala los proyectos de `repos` (con `PROYECTOS_TOKEN`).
- `crear_casos.py`: casos de texto a partir de dos `.srt` o dos textos alineados.
- `inventario.py` / `inventario.json`: dónde se usa IA en cada proyecto (solo lee; se lanza a mano).
- Tests: `python3 -m unittest discover -s tests` (también corren en la Action).

Cupos de los proveedores: OpenRouter, 50 peticiones al día para toda la cuenta; Groq, 200.000 tokens al día por modelo; Gemini, 20 peticiones al día por modelo. El vigía corre a las 06:11 UTC, antes de que el de Gemini se ponga a cero.

Qué tienes que hacer tú para ponerlo en marcha: **[GUIA.md](GUIA.md)**.
