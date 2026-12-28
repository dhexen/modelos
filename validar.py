"""Validación por proyecto: cada tarea declara CÓMO se prueba un modelo.

Dos tipos (campo `validacion.tipo` en proyectos.json):

- `comando`: la prueba la hace el propio proyecto (p. ej. `npm run medir` en hellotalk), con su código y
  sus datos, que pueden ser privados. Se ejecuta en la carpeta del proyecto sustituyendo `{modelo}` y
  `{proveedor}`, con VIGIA_CUPO_<PROVEEDOR> = lo que puede gastar hoy; la ÚLTIMA línea de stdout es JSON:
  {"puntuacion": 0..1, "aprobado": bool, "completo": bool, "progreso": "37/100", "gastadas": {"groq": 12}}.
  Si no ha terminado (completo=false) se sigue otro día: el proyecto guarda por dónde va.
- `texto_referencia`: texto largo origen + traducción/corrección buena. Se parte en lotes, se pide
  el resultado con formato `n|texto` y se mide cobertura (¿vuelven todas las líneas?), similitud
  y coincidencia exacta frente a la referencia. Aprobado = cobertura 100 %, similitud >= minimo y,
  con `max_segundos_lote`, que cada lote tarde de media como mucho eso (el buzón de hellotalk corta a
  los 55 s: un modelo lento no sirve aunque traduzca bien).
  Dos traducciones buenas no coinciden letra a letra: una traducción cuidada da ~0,77 de similitud
  frente a la referencia TED (medido el 06-12-2026), así que el mínimo tiene que ir por debajo.

Los resultados se guardan en resultados/cache.json (la Action lo sube al repo) y valen `remedir_dias`
(por tarea): mientras tanto no se gasta nada en ese modelo.
"""
import difflib, hashlib, json, math, os, re, subprocess, time, urllib.request
from pathlib import Path
from urllib.error import HTTPError

AQUI = Path(__file__).resolve().parent
PUERTAS = {
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
}


def llamar_modelo(modelo, proveedor, prompt, timeout=180):
    url, var = PUERTAS[proveedor]
    llave = os.environ.get(var)
    if not llave:
        raise RuntimeError(f"falta {var}")
    cuerpo = json.dumps({"model": modelo, "temperature": 0,
                         "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(url, cuerpo, {"Authorization": f"Bearer {llave}",
                                               "Content-Type": "application/json", "User-Agent": "vigia-modelos"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["choices"][0]["message"]["content"] or ""


def norm(t):
    return re.sub(r"\s+", " ", t.strip().lower())


def parsear(respuesta, n_inicial, cuantas):
    """Líneas `n|texto` → {n: texto}; ignora lo que no encaje (razonamiento, vallas de código)."""
    out = {}
    for l in respuesta.splitlines():
        m = re.match(r"^\s*(\d+)\s*\|\s*(.*)$", l)
        if m and n_inicial <= int(m.group(1)) < n_inicial + cuantas:
            out[int(m.group(1))] = m.group(2).strip()
    return out


def evaluar_texto(cfg, modelo, proveedor, base, llamar=llamar_modelo):
    casos = json.loads((Path(base) / cfg["casos"]).read_text(encoding="utf-8"))  # [{"entrada":..., "esperado":...}]
    lote = cfg.get("lote", 40)
    consigna = cfg.get("consigna", "Traduce al español cada línea.")
    devueltas = exactas = 0
    simil, tiempos = [], []
    for ini in range(0, len(casos), lote):
        trozo = casos[ini:ini + lote]
        prompt = (f"{consigna}\nDevuelve EXACTAMENTE {len(trozo)} líneas con el formato `n|texto`, "
                  "con el mismo n de entrada, sin comentarios.\n\n"
                  + "\n".join(f"{ini + i}|{c['entrada']}" for i, c in enumerate(trozo)))
        t0 = time.monotonic()
        got = parsear(llamar(modelo, proveedor, prompt), ini, len(trozo))
        tiempos.append(time.monotonic() - t0)
        for i, c in enumerate(trozo):
            if ini + i in got:
                devueltas += 1
                exactas += norm(got[ini + i]) == norm(c["esperado"])
                simil.append(difflib.SequenceMatcher(None, norm(got[ini + i]), norm(c["esperado"])).ratio())
            else:
                simil.append(0.0)
    n = len(casos)
    r = {"cobertura": devueltas / n, "exacto": exactas / n, "similitud": sum(simil) / n}
    r["puntuacion"] = round(r["similitud"], 4)
    r["segundos_lote"] = round(sum(tiempos) / len(tiempos), 1)
    r["aprobado"] = (r["cobertura"] >= 1.0 and r["similitud"] >= cfg.get("minimo_similitud", 0.65)
                     and r["exacto"] >= cfg.get("minimo_exacto", 0.0)
                     and r["segundos_lote"] <= cfg.get("max_segundos_lote", float("inf")))
    return r


def entorno_comando(cfg, cupo):
    """El entorno del comando: el de la Action, más los renombres de la tarea (`env`: {"DB_URL": "GRIMORIO_DB_URL"})
    y lo que puede gastar de cada proveedor (VIGIA_CUPO_GROQ=…)."""
    env = dict(os.environ)
    for destino, origen in (cfg.get("env") or {}).items():
        if os.environ.get(origen):
            env[destino] = os.environ[origen]
    for prov, n in (cupo or {}).items():
        env[f"VIGIA_CUPO_{prov.upper()}"] = str(max(0, int(n)))
    return env


def evaluar_comando(cfg, modelo, proveedor, base, cupo=None):
    """Ejecuta la prueba del propio proyecto. Su ÚLTIMA línea de stdout es JSON:
    {"puntuacion": 0..1, "aprobado": bool, "completo": bool, "progreso": "37/100", "gastadas": {"groq": 12}, ...}.
    Ojo: los registros de la Action son públicos. De la salida del comando no se enseña nada salvo esa línea,
    y si falla, solo el código y el final de su última línea de error."""
    cmd = [a.replace("{modelo}", modelo).replace("{proveedor}", proveedor).replace("{aqui}", str(AQUI)) for a in cfg["comando"]]
    p = subprocess.run(cmd, cwd=base, capture_output=True, text=True, timeout=cfg.get("timeout", 3600),
                       env=entorno_comando(cfg, cupo), encoding="utf-8", errors="replace")
    lineas = p.stdout.strip().splitlines()
    try:
        r = json.loads(lineas[-1])
    except (IndexError, ValueError):
        ultima = (p.stderr.strip().splitlines() or [""])[-1]
        raise RuntimeError(f"comando sin nota (código {p.returncode}): {ultima[-120:]}")
    out = {"puntuacion": float(r.get("puntuacion", 0)), "aprobado": bool(r.get("aprobado")),
           "completo": bool(r.get("completo", True)), "gastadas": r.get("gastadas") or {}}
    for k in ("progreso", "detalle", "error"):
        if r.get(k) is not None:
            out[k] = r[k]
    return out


def disponible(cfg, base):
    """¿Se puede validar ahora? (casos presentes / comando declarado y, si se pide, su fichero en el proyecto)"""
    if cfg.get("tipo") == "texto_referencia":
        return (Path(base) / cfg["casos"]).exists()
    if cfg.get("tipo") != "comando" or not cfg.get("comando"):
        return False
    return not cfg.get("requiere") or (Path(base) / cfg["requiere"]).exists()


def peticiones_texto(cfg, base):
    """Cuántas peticiones cuesta una prueba de texto: una por lote."""
    n = len(json.loads((Path(base) / cfg["casos"]).read_text(encoding="utf-8")))
    return math.ceil(n / cfg.get("lote", 40))


RUTA_CACHE = AQUI / "resultados" / "cache.json"


def validar(clave_tarea, cfg, modelo, proveedor, base, cache_dias=5, llamar=llamar_modelo, cupo=None):
    """Evalúa con caché (resultados/cache.json, que la Action guarda en el repo). Devuelve dict con
    puntuacion/aprobado/gastadas; {"error": ...} cuenta como no aprobado. `cupo` es lo que queda hoy de cada
    proveedor ({"groq": 40, …}); None = sin límite (pruebas a mano). Un resultado a medias o sin cupo no se guarda."""
    ruta = RUTA_CACHE
    cache = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    huella = hashlib.sha1(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:8]
    if cfg.get("tipo") == "texto_referencia":  # si cambian los casos, caduca
        huella += hashlib.sha1((Path(base) / cfg["casos"]).read_bytes()).hexdigest()[:8]
    k = f"{clave_tarea}|{modelo}|{huella}"
    if k in cache and time.time() - cache[k]["cuando"] < cache_dias * 86400:
        return {**cache[k]["resultado"], "gastadas": {}, "de_cache": True}
    # Contar las peticiones que realmente se intentan: un 429 en el primer lote
    # no consume tres intentos ni constituye una medición de la calidad.
    intentos = 0

    def contar(*args):
        nonlocal intentos
        intentos += 1
        return llamar(*args)

    try:
        if cfg["tipo"] == "texto_referencia":
            necesita = peticiones_texto(cfg, base)
            if cupo is not None and cupo.get(proveedor, 0) < necesita:
                return {"error": f"sin cupo de {proveedor} hoy ({necesita} peticiones)", "aprobado": False,
                        "puntuacion": 0.0, "gastadas": {}, "sin_cupo": True}
            if llamar is llamar_modelo and proveedor in PUERTAS and not os.environ.get(PUERTAS[proveedor][1]):
                return {"error": f"falta {PUERTAS[proveedor][1]}", "aprobado": False,
                        "aplazado": True, "gastadas": {}}
            r = evaluar_texto(cfg, modelo, proveedor, base, contar)
            r["gastadas"] = {proveedor: intentos}
        else:
            r = evaluar_comando(cfg, modelo, proveedor, base, cupo)
    except Exception as e:  # no se cachean los errores de transporte
        gastadas = {proveedor: intentos} if intentos else {}
        if isinstance(e, HTTPError) and e.code == 429:
            # No sabemos si es cuota del día o saturación de un proveedor: no
            # mostramos cuerpo de error, no cacheamos ni puntuamos el modelo.
            return {"error": "HTTP 429: límite de solicitudes; pendiente de volver a probar",
                    "aprobado": False, "aplazado": True, "gastadas": gastadas}
        return {"error": str(e)[:160], "aprobado": False, "puntuacion": 0.0, "gastadas": gastadas}
    if r.get("completo", True) and not r.get("error"):
        cache[k] = {"cuando": time.time(), "resultado": {x: v for x, v in r.items() if x != "gastadas"}}
        ruta.parent.mkdir(exist_ok=True)
        ruta.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
    return r
