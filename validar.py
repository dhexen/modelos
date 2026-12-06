"""Validación por proyecto: cada tarea declara CÓMO se prueba un modelo.

Dos tipos (campo `validacion.tipo` en proyectos.json):

- `comando`: el proyecto ya tiene su propio banco de pruebas (p. ej. `npm run muestra` en hellotalk).
  Se ejecuta en la carpeta del proyecto sustituyendo `{modelo}` y `{proveedor}`; la ÚLTIMA línea de
  stdout debe ser JSON: {"puntuacion": 0..1, "aprobado": true|false}.
- `texto_referencia`: texto largo origen + traducción/corrección buena. Se parte en lotes, se pide
  el resultado con formato `n|texto` y se mide cobertura (¿vuelven todas las líneas?), similitud
  y coincidencia exacta frente a la referencia. Aprobado = cobertura 100 %, similitud >= minimo y,
  con `max_segundos_lote`, que cada lote tarde de media como mucho eso (el buzón de hellotalk corta a
  los 55 s: un modelo lento no sirve aunque traduzca bien).
  Dos traducciones buenas no coinciden letra a letra: una traducción cuidada da ~0,77 de similitud
  frente a la referencia TED (medido el 06-12-2026), así que el mínimo tiene que ir por debajo.

Los resultados se guardan en resultados/cache.json para no gastar cupo gratuito en cada ejecución.
"""
import difflib, hashlib, json, os, re, subprocess, time, urllib.request
from pathlib import Path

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


def evaluar_comando(cfg, modelo, proveedor, base):
    cmd = [a.replace("{modelo}", modelo).replace("{proveedor}", proveedor).replace("{aqui}", str(AQUI)) for a in cfg["comando"]]
    p = subprocess.run(cmd, cwd=base, capture_output=True, text=True, timeout=cfg.get("timeout", 1800))
    if p.returncode != 0:
        raise RuntimeError(f"comando falló ({p.returncode}): {p.stderr.strip()[-200:]}")
    r = json.loads(p.stdout.strip().splitlines()[-1])
    return {"puntuacion": float(r["puntuacion"]), "aprobado": bool(r["aprobado"])}


def disponible(cfg, base):
    """¿Se puede validar ahora? (fichero de casos presente / comando declarado)"""
    if cfg.get("tipo") == "texto_referencia":
        return (Path(base) / cfg["casos"]).exists()
    return cfg.get("tipo") == "comando" and bool(cfg.get("comando"))


def validar(clave_tarea, cfg, modelo, proveedor, base, cache_dias=5, llamar=llamar_modelo):
    """Evalúa con caché. Devuelve dict con puntuacion/aprobado, o {"error": ...} (cuenta como no aprobado)."""
    ruta = AQUI / "resultados" / "cache.json"
    cache = json.loads(ruta.read_text()) if ruta.exists() else {}
    huella = hashlib.sha1(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:8]
    if cfg.get("tipo") == "texto_referencia":  # si cambian los casos, caduca
        huella += hashlib.sha1((Path(base) / cfg["casos"]).read_bytes()).hexdigest()[:8]
    k = f"{clave_tarea}|{modelo}|{huella}"
    if k in cache and time.time() - cache[k]["cuando"] < cache_dias * 86400:
        return cache[k]["resultado"]
    try:
        r = (evaluar_texto(cfg, modelo, proveedor, base, llamar) if cfg["tipo"] == "texto_referencia"
             else evaluar_comando(cfg, modelo, proveedor, base))
    except Exception as e:
        return {"error": str(e)[:200], "aprobado": False, "puntuacion": 0.0}  # no se cachea: puede ser un 429 pasajero
    cache[k] = {"cuando": time.time(), "resultado": r}
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_text(json.dumps(cache, indent=1))
    return r
