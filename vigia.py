#!/usr/bin/env python3
"""Vigía de modelos gratuitos: busca, puntúa, elige titular + 2 reservas por tarea
y (con --aplicar) los escribe en los proyectos. Solo biblioteca estándar.
Lo lanza cada semana la GitHub Action .github/workflows/vigia.yml (ver GUIA.md).

  python3 vigia.py                 # informe, no toca nada
  python3 vigia.py --aplicar       # reescribe los destinos y hace commit en cada proyecto tocado
  python3 vigia.py --aplicar --push --correo   # lo que hace la Action
  python3 vigia.py --offline f.json  # usa un catálogo guardado (pruebas)
"""
import argparse, json, os, re, smtplib, subprocess, sys, time, urllib.request
from email.message import EmailMessage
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
NO_VALEN = re.compile(r"(embed|vision|-vl\b|audio|image|moderat|guard|router|whisper|tts|tool-?call)", re.I)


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
        b = parametros_b(m["id"])
        if 0 < b < 8:  # tan pequeños no corrigen ni traducen bien: no gastar cupo probándolos
            continue
        meses = (ahora - m["creado"]) / (30 * 86400) if m["creado"] else 24
        # Sin tamaño en el nombre, valor intermedio: antes contaba como «rapidísimo» y un modelo
        # de nombre opaco empataba arriba con los buenos (visto el 06-12-2026 en OpenRouter).
        tam, rap = (0.2, 0.3) if b == 0 else (normaliza(b, 7, 400), 1 - normaliza(b, 20, 300))
        sc = (pesos.get("tamano", 0) * tam
              + pesos.get("reciente", 0) * (1 - normaliza(meses, 0, 18))
              + pesos.get("contexto", 0) * normaliza(m["contexto"], 8_000, 200_000)
              + pesos.get("razona", 0) * (1.0 if m["razona"] else 0.0)
              + pesos.get("rapido", 0) * rap)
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
    carpeta = carpeta_validacion(cfg, base, tarea)
    cand = tarea.get("candidatos", {})
    por_id = {m["id"]: m for m in catalogo}
    todos = [por_id[i] for i in cand.get("fijos", []) if i in por_id]
    ranking = puntuar([m for m in catalogo if compatible(m) and m["texto"] and not NO_VALEN.search(m["id"])
                       and not any(e.lower() in m["id"].lower() for e in tarea.get("excluir", []))], tarea["perfil"])
    for m in ranking:  # por id: un fijo y el mismo modelo del ranking son dicts distintos
        if m["id"] not in {x["id"] for x in todos} and len(todos) < cand.get("max_evaluar", 8):
            todos.append(m)
    filas, buenos = [], []
    for m in todos:
        r = validar.validar(clave, cfg, m["id"], m["proveedor"], carpeta, llamar=llamar)
        filas.append((m, r))
        if r.get("aprobado"):
            buenos.append((r["puntuacion"], m["puntos"] if "puntos" in m else 0, m))
    buenos.sort(key=lambda x: (-x[0], -x[1]))
    return [m for _, _, m in buenos[:3]], filas


def carpeta_validacion(cfg, base, tarea):
    """Los casos de texto viven en este repo (validacion/); un comando se ejecuta en la carpeta del proyecto."""
    return AQUI if cfg.get("tipo") == "texto_referencia" else Path(base) / tarea["proyecto"]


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


def aplicar_constante(destino, ruta, modelos):
    """Reescribe `const NOMBRE = "a,b,c";` en un fichero de código (p. ej. POR_DEFECTO de hellotalk)."""
    if not ruta.exists():
        return False, f"{ruta} no existe"
    texto = ruta.read_text(encoding="utf-8")
    nuevo = ",".join(modelos)
    patron = re.compile(r"(\bconst\s+" + re.escape(destino["nombre"]) + r"\s*(?::\s*\w+\s*)?=\s*)([\"'])([^\"']*)\2")
    hallados = patron.findall(texto)
    if len(hallados) != 1:
        return False, f"const {destino['nombre']} aparece {len(hallados)} veces en {ruta.name}: no toco nada"
    if hallados[0][2] == nuevo:
        return False, "sin cambios"
    ruta.write_text(patron.sub(lambda m: f"{m.group(1)}{m.group(2)}{nuevo}{m.group(2)}", texto), encoding="utf-8")
    return True, f"{destino['nombre']} = {nuevo} (antes: {hallados[0][2]})"


def etiqueta(d):
    return d.get("nombre") or d.get("clave")


def git(carpeta, *a):
    return subprocess.run(["git", "-C", str(carpeta), *a], capture_output=True, text=True)


def mandar_correo(asunto, texto):
    """Gmail con contraseña de aplicación, como la vigía de hellotalk. Sin credenciales no hace nada."""
    user, clave = os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")
    if not user or not clave:
        print("(sin GMAIL_USER / GMAIL_APP_PASSWORD: no mando correo)")
        return False
    msg = EmailMessage()
    msg["From"] = f"Vigía de modelos <{user}>"
    msg["To"] = os.environ.get("VIGIA_PARA") or user
    msg["Subject"] = asunto
    msg.set_content(texto)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as s:
        s.login(user, clave)
        s.send_message(msg)
    print(f"→ correo a {msg['To']}")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--push", action="store_true", help="tras el commit, git push en cada proyecto tocado")
    ap.add_argument("--correo", action="store_true", help="manda el informe por Gmail si hay cambios o avisos")
    ap.add_argument("--offline", help="catálogo JSON guardado en vez de consultar la red")
    ap.add_argument("--tarea", help="ejecutar solo esta tarea (id de proyectos.json)")
    ap.add_argument("--sin-validar", action="store_true", help="ignora las validaciones: solo heurística")
    ap.add_argument("--base", default=str(RAIZ), help="carpeta con los proyectos")
    a = ap.parse_args(argv)
    cfg = json.loads((AQUI / "proyectos.json").read_text(encoding="utf-8"))
    avisos = []
    if a.offline:
        cat = json.loads(Path(a.offline).read_text())
    else:
        cat = []
        for f in (catalogo_openrouter, catalogo_groq):
            try:
                cat += f()
            except Exception as e:  # un proveedor caído no debe parar el vigía
                print(f"AVISO: {f.__name__} falló: {e}", file=sys.stderr)
                avisos.append(f"⚠ {f.__name__} falló: {e}")
        if not cat:
            print("ERROR: sin catálogo; no cambio nada", file=sys.stderr)
            if a.correo:
                mandar_correo("Vigía de modelos: sin catálogo", "\n".join(avisos) or "Sin catálogo de modelos.")
            return 1
    informe = [f"# Informe del vigía · {datetime.now(timezone.utc):%Y-%m-%d}", f"{len(cat)} modelos gratuitos vistos.\n", *avisos]
    tocados, cambios = {}, []
    for t in cfg["tareas"]:
        if a.tarea and t["id"] != a.tarea:
            continue
        informe.append(f"## {t['id']} ({t['proyecto']})")
        if t.get("delegado"):
            informe.append(f"- delegado: {t['delegado']} (aquí no se mide ni se escribe nada)")
            continue
        v = t.get("validacion")
        if v and not a.sin_validar and validar.disponible(v, carpeta_validacion(v, a.base, t)):
            top, filas = elegir_validado(cat, t, a.base, t["id"])
            for m, r in filas:
                estado = "✔" if r.get("aprobado") else ("✘ " + r["error"] if "error" in r else "✘")
                extra = f" · {r['segundos_lote']} s/lote" if "segundos_lote" in r else ""
                informe.append(f"  · validado `{m['id']}`: {r.get('puntuacion', 0):.3f}{extra} {estado}")
            minimo = t.get("min_aplicar", 3)
            if len(top) < minimo:
                informe.append(f"- ⚠ solo {len(top)} aprobados (hacen falta {minimo}): no cambio nada")
                continue
        else:
            top = elegir(cat, t)
            informe.append("- ⚠ SIN VALIDAR (sin prueba configurada o sin sus casos): solo heurística")
            if v and not a.sin_validar:  # la prueba existe pero no se puede correr: no se toca el proyecto
                informe.append(f"- ⚠ falta {v.get('casos') or 'el comando de validación'}: no aplico nada")
                continue
        for rol, m in zip(["titular", "reserva 1", "reserva 2"], top):
            informe.append(f"- {rol}: `{m['id']}` ({m['proveedor']}, {m.get('puntos', 0)})")
        if len(top) < t.get("min_aplicar", 3):
            informe.append("- ⚠ menos candidatos de los necesarios: no aplico nada")
            continue
        ids = [nombre_para_proyecto(m) for m in top]
        for d in t["destinos"]:
            if not d.get("auto", True):
                informe.append(f"  · {d['fichero']}: propuesta `{etiqueta(d)}={','.join(ids)}` (auto=false, no se escribe)")
                continue
            proy = d.get("proyecto", t["proyecto"])
            ruta = Path(a.base) / proy / d["fichero"]
            if not a.aplicar:
                informe.append(f"  · (simulación) {proy}/{d['fichero']}: {etiqueta(d)}={','.join(ids)}")
                continue
            aplicar = aplicar_constante if d.get("tipo") == "constante" else aplicar_env
            cambio, msg = aplicar(d, ruta, ids)
            informe.append(f"  · {proy}/{d['fichero']}: {msg}")
            if cambio:
                tocados.setdefault(proy, set()).add(d["fichero"])
                cambios.append(f"{t['id']}: {msg}")
    for proy, fs in tocados.items():
        carpeta = Path(a.base) / proy
        git(carpeta, "add", *sorted(fs))
        detalle = "\n".join(cambios)
        r = git(carpeta, "commit", "-m", "Vigía de modelos: modelos gratuitos actualizados\n\n"
                f"{detalle}\n\nLo hace la Action semanal de dhexen/modelos (vigia.py); el informe está allí.")
        informe.append(f"- commit en {proy}: {'ok' if r.returncode == 0 else r.stderr.strip()}")
        if r.returncode == 0 and a.push:
            r = git(carpeta, "push")
            informe.append(f"- push en {proy}: {'ok' if r.returncode == 0 else '⚠ ' + r.stderr.strip()[-300:]}")
    txt = "\n".join(informe) + "\n"
    (AQUI / "informes").mkdir(exist_ok=True)
    (AQUI / "informes" / "ultimo.md").write_text(txt, encoding="utf-8")
    print(txt)
    if a.correo:
        if cambios or any("⚠" in l for l in informe):
            mandar_correo("Vigía de modelos: " + ("modelos cambiados" if cambios else "hay avisos"), txt)
        else:
            print("(sin cambios ni avisos: no mando correo)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
