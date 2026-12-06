#!/usr/bin/env python3
"""Vigía de modelos gratuitos: busca, puntúa, elige titular + 2 reservas por tarea
y (con --aplicar) los escribe en los proyectos. Solo biblioteca estándar.

  python3 vigia.py                 # informe, no toca nada
  python3 vigia.py --aplicar       # reescribe los destinos y deja un commit local en cada proyecto
  python3 vigia.py --offline f.json  # usa un catálogo guardado (pruebas)
"""
import argparse, json, os, re, subprocess, sys, time, urllib.request
import validar
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
PERFILES = {  # pesos de cada criterio (0-1 ya normalizado)
    "precision": {"tamano": 0.45, "reciente": 0.25, "contexto": 0.10, "razona": 0.20},
    "traduccion": {"tamano": 0.25, "reciente": 0.15, "contexto": 0.40, "razona": 0.0, "rapido": 0.20},
}
# ids de OpenRouter que no son para texto-a-texto o no sirven como corrector/traductor
NO_VALEN = re.compile(r"(embed|vision|-vl\b|audio|image|moderat|guard|router|whisper|tts)", re.I)


def get_json(url, cabeceras=None):
    req = urllib.request.Request(url, headers={"User-Agent": "vigia-modelos", **(cabeceras or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def catalogo_openrouter():
    out = []
    for m in get_json("https://openrouter.ai/api/v1/models")["data"]:
        p = m.get("pricing", {})
        if not (str(p.get("prompt")) in ("0", "0.0") and str(p.get("completion")) in ("0", "0.0")):
            continue
        out.append({"id": m["id"], "proveedor": "openrouter", "contexto": m.get("context_length") or 0,
                    "creado": m.get("created") or 0,
                    "razona": "reasoning" in (m.get("supported_parameters") or []),
                    "texto": "text" in (m.get("architecture", {}).get("output_modalities") or ["text"])})
    return out


def catalogo_groq():
    llave = os.environ.get("GROQ_API_KEY")
    if not llave:
        return []
    out = []
    for m in get_json("https://api.groq.com/openai/v1/models", {"Authorization": f"Bearer {llave}"})["data"]:
        if m.get("active", True):
            out.append({"id": m["id"], "proveedor": "groq", "contexto": m.get("context_window") or 0,
                        "creado": m.get("created") or 0, "razona": "oss" in m["id"] or "qwen" in m["id"],
                        "texto": True})
    return out


def parametros_b(id_):
    """Tamaño en miles de millones, sacado del nombre (120b, a55b → total 550b)."""
    nums = [float(x) for x in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)b\b", id_.lower())]
    return max(nums) if nums else 0.0


def normaliza(valor, lo, hi):
    return 0.0 if hi <= lo else max(0.0, min(1.0, (valor - lo) / (hi - lo)))


def puntuar(modelos, perfil, ahora=None):
    ahora = ahora or time.time()
    pesos = PERFILES[perfil]
    res = []
    for m in modelos:
        meses = (ahora - m["creado"]) / (30 * 86400) if m["creado"] else 24
        sc = (pesos.get("tamano", 0) * normaliza(parametros_b(m["id"]), 7, 400)
              + pesos.get("reciente", 0) * (1 - normaliza(meses, 0, 18))
              + pesos.get("contexto", 0) * normaliza(m["contexto"], 8_000, 200_000)
              + pesos.get("razona", 0) * (1.0 if m["razona"] else 0.0)
              + pesos.get("rapido", 0) * (1 - normaliza(parametros_b(m["id"]), 20, 300)))
        res.append({**m, "puntos": round(sc, 3)})
    return sorted(res, key=lambda x: -x["puntos"])


def compatible(m):
    """Solo ids que los proyectos sabrán enrutar: «:free» → OpenRouter, con barra → Groq."""
    if m["id"].startswith("~"):  # alias móviles de OpenRouter, duplican a un modelo concreto
        return False
    return m["id"].endswith(":free") if m["proveedor"] == "openrouter" else "/" in m["id"]


def elegir(catalogo, tarea, ahora=None):
    """Titular + 2 reservas, de proveedores distintos cuando se puede (un cupo agotado no tumba a los tres)."""
    excl = [e.lower() for e in tarea.get("excluir", [])]
    ok = [m for m in catalogo if m["texto"] and compatible(m) and not NO_VALEN.search(m["id"])
          and not any(e in m["id"].lower() for e in excl) and m["contexto"] >= 8000]
    ranking = puntuar(ok, tarea["perfil"], ahora)
    top, vistos = [], set()
    for m in ranking:  # primero uno por proveedor, luego se rellena
        if m["proveedor"] not in vistos:
            top.append(m); vistos.add(m["proveedor"])
    top = top[:3]
    for m in ranking:
        if len(top) >= 3:
            break
        if m not in top:
            top.append(m)
    return top[:3]


def elegir_validado(catalogo, tarea, base, clave, llamar=validar.llamar_modelo):
    """Preselecciona candidatos (fijos + mejores del ranking), los valida con la prueba DE ESE proyecto
    y devuelve (top, filas_informe, validado). Solo cuentan los aprobados; los reserva se rellenan por puntuación."""
    cfg = tarea["validacion"]
    carpeta = Path(base) / tarea["proyecto"]
    cand = tarea.get("candidatos", {})
    por_id = {m["id"]: m for m in catalogo}
    todos = [por_id[i] for i in cand.get("fijos", []) if i in por_id]
    ranking = puntuar([m for m in catalogo if compatible(m) and m["texto"] and not NO_VALEN.search(m["id"])
                       and not any(e.lower() in m["id"].lower() for e in tarea.get("excluir", []))], tarea["perfil"])
    for m in ranking:
        if m not in todos and len(todos) < cand.get("max_evaluar", 8):
            todos.append(m)
    filas, buenos = [], []
    for m in todos:
        r = validar.validar(clave, cfg, m["id"], m["proveedor"], carpeta, llamar=llamar)
        filas.append((m, r))
        if r.get("aprobado"):
            buenos.append((r["puntuacion"], m["puntos"] if "puntos" in m else 0, m))
    buenos.sort(key=lambda x: (-x[0], -x[1]))
    return [m for _, _, m in buenos[:3]], filas


def nombre_para_proyecto(m):
    """Convención de los proyectos: «:free» → OpenRouter; con barra → Groq; sin barra → Gemini."""
    return m["id"]


def aplicar_env(destino, ruta, modelos):
    if not ruta.exists():
        return False, f"{ruta} no existe"
    lineas = ruta.read_text().splitlines(keepends=True)
    nuevo = ",".join(modelos)
    for i, l in enumerate(lineas):
        m = re.match(rf"^(\s*{re.escape(destino['clave'])}\s*=)([^#\n]*?)(\s*(#.*)?)$", l.rstrip("\n"))
        if m:
            if m.group(2).strip() == nuevo:
                return False, "sin cambios"
            lineas[i] = f"{m.group(1)}{nuevo}{m.group(3)}\n"
            ruta.write_text("".join(lineas))
            return True, f"{destino['clave']}={nuevo}"
    return False, f"{destino['clave']} no está en {ruta.name} (no se crea)"


def aplicar_json(destino, ruta, modelos):
    """Pone «clave»: "a,b,c" en un JSON de ajustes ya existente (no lo crea; conserva el resto de claves)."""
    if not ruta.exists():
        return False, f"{ruta} no existe (¿ani-web no se ha ejecutado en este PC?)"
    datos = json.loads(ruta.read_text())
    nuevo = ",".join(modelos)
    if datos.get(destino["clave"]) == nuevo:
        return False, "sin cambios"
    datos[destino["clave"]] = nuevo
    tmp = ruta.with_suffix(ruta.suffix + ".nuevo")
    tmp.write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(ruta)
    return True, f"{destino['clave']}={nuevo}"


def git(carpeta, *a):
    return subprocess.run(["git", "-C", str(carpeta), *a], capture_output=True, text=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--offline", help="catálogo JSON guardado en vez de consultar la red")
    ap.add_argument("--tarea", help="ejecutar solo esta tarea (id de proyectos.json)")
    ap.add_argument("--sin-validar", action="store_true", help="ignora las validaciones: solo heurística")
    ap.add_argument("--base", default=str(RAIZ), help="carpeta con los proyectos")
    a = ap.parse_args(argv)
    cfg = json.loads((AQUI / "proyectos.json").read_text())
    if a.offline:
        cat = json.loads(Path(a.offline).read_text())
    else:
        cat = []
        for f in (catalogo_openrouter, catalogo_groq):
            try:
                cat += f()
            except Exception as e:  # un proveedor caído no debe parar el vigía
                print(f"AVISO: {f.__name__} falló: {e}", file=sys.stderr)
        if not cat:
            print("ERROR: sin catálogo; no cambio nada", file=sys.stderr)
            return 1
    informe = [f"# Informe del vigía · {datetime.now(timezone.utc):%Y-%m-%d}", f"{len(cat)} modelos gratuitos vistos.\n"]
    tocados = {}
    for t in cfg["tareas"]:
        if a.tarea and t["id"] != a.tarea:
            continue
        informe.append(f"## {t['id']} ({t['proyecto']})")
        if t.get("delegado"):
            informe.append(f"- delegado: {t['delegado']} (aquí no se mide ni se escribe nada)")
            continue
        v = t.get("validacion")
        if v and not a.sin_validar and validar.disponible(v, Path(a.base) / t["proyecto"]):
            top, filas = elegir_validado(cat, t, a.base, t["id"])
            for m, r in filas:
                estado = "✔" if r.get("aprobado") else ("✘ " + r["error"] if "error" in r else "✘")
                informe.append(f"  · validado `{m['id']}`: {r.get('puntuacion', 0):.3f} {estado}")
            minimo = t.get("min_aplicar", 3)
            if len(top) < minimo:
                informe.append(f"- ⚠ solo {len(top)} aprobados (hacen falta {minimo}): no cambio nada")
                continue
        else:
            top = elegir(cat, t)
            informe.append("- ⚠ SIN VALIDAR (sin prueba configurada o sin sus casos): solo heurística")
            if v and not a.sin_validar:  # la prueba existe pero no se puede correr: no se toca el proyecto
                informe.append(f"- ⚠ falta {v.get('casos') or 'el comando de validación'} en {t['proyecto']}: no aplico nada")
                continue
        for rol, m in zip(["titular", "reserva 1", "reserva 2"], top):
            informe.append(f"- {rol}: `{m['id']}` ({m['proveedor']}, {m['puntos']})")
        if len(top) < t.get("min_aplicar", 3):
            informe.append("- ⚠ menos candidatos de los necesarios: no aplico nada")
            continue
        ids = [nombre_para_proyecto(m) for m in top]
        for d in t["destinos"]:
            if not d.get("auto", True):
                informe.append(f"  · {d['fichero']}: propuesta `{d['clave']}={','.join(ids)}` (auto=false, no se escribe)")
                continue
            if d.get("tipo") == "json":  # ajustes de este PC, fuera de git (p. ej. ~/.ani-web.json)
                ruta = Path(d["ruta"]).expanduser()
                if not a.aplicar:
                    informe.append(f"  · (simulación) {ruta}: {d['clave']}={','.join(ids)}")
                    continue
                cambio, msg = aplicar_json(d, ruta, ids)
                informe.append(f"  · {ruta}: {msg}")
                continue
            proy = d.get("proyecto", t["proyecto"])
            ruta = Path(a.base) / proy / d["fichero"]
            if not a.aplicar:
                informe.append(f"  · (simulación) {proy}/{d['fichero']}: {d['clave']}={','.join(ids)}")
                continue
            cambio, msg = aplicar_env(d, ruta, ids)
            informe.append(f"  · {proy}/{d['fichero']}: {msg}")
            if cambio:
                tocados.setdefault(proy, set()).add(d["fichero"])
    for proy, fs in tocados.items():
        carpeta = Path(a.base) / proy
        git(carpeta, "add", *sorted(fs))
        r = git(carpeta, "commit", "-m", "Vigía: modelos gratuitos actualizados\n\nCo-Authored-By: vigia-modelos <noreply@example.com>")
        informe.append(f"- commit local en {proy}: {'ok' if r.returncode == 0 else r.stderr.strip()}")
    txt = "\n".join(informe) + "\n"
    (AQUI / "informes").mkdir(exist_ok=True)
    (AQUI / "informes" / "ultimo.md").write_text(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
