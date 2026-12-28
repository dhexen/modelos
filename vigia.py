#!/usr/bin/env python3
"""Vigía de modelos gratuitos: busca, prueba y elige titular + 2 reservas para cada tarea de
proyectos.json, y (con --publicar) los deja en elegidos.json, que los proyectos leen por su cuenta.
Este repo no escribe en ningún otro: cada proyecto decide si lee la lista y qué hace si no puede.
Solo biblioteca estándar. Lo lanza cada lunes la GitHub Action .github/workflows/vigia.yml.

  python3 vigia.py                      # informe, no toca nada
  python3 vigia.py --publicar --correo  # lo que hace la Action
  python3 vigia.py --tarea ID           # solo esa tarea
  python3 vigia.py --offline f.json     # catálogo guardado (pruebas)

Cada tarea es independiente (ver proyectos.json y README):
  · qué tipo de IA necesita: `entrada` y `salida` (["text"], ["image"], ["text","image"]…);
  · cómo se prueba y contra qué se mide: su propia `validacion` (validar.py);
  · qué modelos no valen (`excluir`), cuáles probar siempre (`candidatos.fijos`) y cuántos.
Sin `validacion` solo sale en el informe: nunca se publica una lista que nadie ha probado.
"""
import argparse, json, os, re, smtplib, sys, time, urllib.request
from email.message import EmailMessage
import validar
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
ELEGIDOS = AQUI / "elegidos.json"
PERFILES = {  # pesos de cada criterio (0-1 ya normalizado) para decidir a quién probar primero
    "precision": {"tamano": 0.45, "reciente": 0.25, "contexto": 0.10, "razona": 0.20},
    "traduccion": {"tamano": 0.25, "reciente": 0.15, "contexto": 0.40, "razona": 0.0, "rapido": 0.20},
    "general": {"tamano": 0.30, "reciente": 0.50, "contexto": 0.20},
}
# Lo que no es un modelo para usar tal cual, sea cual sea la modalidad.
NO_VALEN = re.compile(r"(embed|moderat|guard|router|rerank|tool-?call)", re.I)


def get_json(url, cabeceras=None):
    req = urllib.request.Request(url, headers={"User-Agent": "vigia-modelos", **(cabeceras or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def catalogo_openrouter():
    out = []
    for m in get_json("https://openrouter.ai/api/v1/models")["data"]:
        p = m.get("pricing", {})
        if not all(str(p.get(k, "0")) in ("0", "0.0") for k in ("prompt", "completion", "image", "request")):
            continue
        arq = m.get("architecture") or {}
        out.append({"id": m["id"], "proveedor": "openrouter", "contexto": m.get("context_length") or 0,
                    "creado": m.get("created") or 0,
                    "razona": "reasoning" in (m.get("supported_parameters") or []),
                    "entrada": arq.get("input_modalities") or ["text"],
                    "salida": arq.get("output_modalities") or ["text"]})
    return out


def modalidades_groq(id_):
    """Groq no publica modalidades: se deducen del nombre."""
    i = id_.lower()
    if "whisper" in i:
        return ["audio"], ["text"]
    if "tts" in i or "playai" in i:
        return ["text"], ["audio"]
    return ["text"], ["text"]


def catalogo_groq():
    llave = os.environ.get("GROQ_API_KEY")
    if not llave:
        return []
    out = []
    for m in get_json("https://api.groq.com/openai/v1/models", {"Authorization": f"Bearer {llave}"})["data"]:
        if m.get("active", True):
            ent, sal = modalidades_groq(m["id"])
            out.append({"id": m["id"], "proveedor": "groq", "contexto": m.get("context_window") or 0,
                        "creado": m.get("created") or 0, "razona": "oss" in m["id"] or "qwen" in m["id"],
                        "entrada": ent, "salida": sal})
    return out


def catalogo_gemini():
    """Los modelos de Gemini que contestan con esta clave (todos van por el cupo gratis de la clave)."""
    llave = os.environ.get("GEMINI_API_KEY")
    if not llave:
        return []
    out = []
    for m in get_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", {"x-goog-api-key": llave})["models"]:
        id_ = m["name"].removeprefix("models/")
        if "generateContent" not in (m.get("supportedGenerationMethods") or []):
            continue
        i = id_.lower()
        salida = ["image"] if ("image" in i or "imagen" in i) else ["audio"] if "tts" in i else ["text"]
        out.append({"id": id_, "proveedor": "gemini", "contexto": m.get("inputTokenLimit") or 0, "creado": 0,
                    "razona": bool(m.get("thinking")), "entrada": ["text", "image", "audio"], "salida": salida})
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
    """Solo ids que los proyectos sabrán enrutar: «:free» → OpenRouter, con barra → Groq, sin barra → Gemini."""
    if m["id"].startswith("~"):  # alias móviles de OpenRouter, duplican a un modelo concreto
        return False
    if m["proveedor"] == "openrouter":
        return m["id"].endswith(":free")
    if m["proveedor"] == "gemini":
        return "/" not in m["id"] and not m["id"].endswith(":free")
    return "/" in m["id"]


def apto(m, tarea):
    """¿Sirve este modelo para ESTA tarea? Enrutable, con las modalidades que pide y sin excluir."""
    ent, sal = tarea.get("entrada", ["text"]), tarea.get("salida", ["text"])
    if not (compatible(m) and set(ent) <= set(m["entrada"]) and set(sal) <= set(m["salida"])):
        return False
    if NO_VALEN.search(m["id"]) or any(e.lower() in m["id"].lower() for e in tarea.get("excluir", [])):
        return False
    if tarea.get("proveedores") and m["proveedor"] not in tarea["proveedores"]:
        return False
    return "text" not in ent or m["contexto"] >= tarea.get("contexto_minimo", 8000)


def elegir(catalogo, tarea, ahora=None):
    """Sin prueba: titular + 2 reservas por puntuación, de proveedores distintos si se puede. Solo informe."""
    ranking = puntuar([m for m in catalogo if apto(m, tarea)], tarea.get("perfil", "general"), ahora)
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


def carpeta_validacion(cfg, base, tarea):
    """Los casos de texto viven en este repo (validacion/); un comando se ejecuta en la carpeta del proyecto."""
    return AQUI if cfg.get("tipo") == "texto_referencia" else Path(base) / tarea["proyecto"]


def cupo_de_tarea(cupo, tarea, gastado):
    """Lo que esta tarea puede gastar ahora: lo que queda hoy, sin pasar de su tope (`cupo` de la tarea)."""
    if cupo is None:
        return None
    tope = tarea.get("cupo") or {}
    return {p: max(0, min(n, tope[p] - gastado.get(p, 0)) if p in tope else n) for p, n in cupo.items()}


def elegir_validado(catalogo, tarea, base, clave, llamar=validar.llamar_modelo, cupo=None):
    """Candidatos (fijos + mejores del ranking), probados con la prueba DE ESA tarea.
    Devuelve (top, filas_informe). Solo cuentan los aprobados, ordenados por su nota.
    `cupo` ({"groq": 40, …}) es lo que queda hoy y se va descontando; None = sin límite."""
    cfg = tarea["validacion"]
    carpeta = carpeta_validacion(cfg, base, tarea)
    cand = tarea.get("candidatos", {})
    aptos = [m for m in catalogo if apto(m, tarea)]
    por_id = {m["id"]: m for m in aptos}
    todos = [por_id[i] for i in cand.get("fijos", []) if i in por_id]
    for m in puntuar(aptos, tarea.get("perfil", "general")):  # por id: un fijo y el del ranking son dicts distintos
        if m["id"] not in {x["id"] for x in todos} and len(todos) < cand.get("max_evaluar", 6):
            todos.append(m)
    filas, buenos, gastado = [], [], {}
    for m in todos:
        r = validar.validar(clave, cfg, m["id"], m["proveedor"], carpeta, llamar=llamar,
                            cupo=cupo_de_tarea(cupo, tarea, gastado), cache_dias=tarea.get("remedir_dias", 7))
        for p, n in (r.get("gastadas") or {}).items():
            gastado[p] = gastado.get(p, 0) + n
            if cupo is not None:
                cupo[p] = max(0, cupo.get(p, 0) - n)
        filas.append((m, r))
        if r.get("aprobado"):
            buenos.append((r["puntuacion"], m.get("puntos", 0), m, r))
    buenos.sort(key=lambda x: (-x[0], -x[1]))
    return [(m, r) for _, _, m, r in buenos[:3]], filas


def diagnostico_comando(cfg, base, proyecto, comprobar_secretos=True):
    """Diagnóstico sin valores privados: distingue descarga, fichero y credencial."""
    avisos = []
    if not Path(base).is_dir():
        avisos.append(f"proyecto {proyecto} no descargado (revisar PROYECTOS_TOKEN y el paso Descargar los proyectos)")
    elif not validar.disponible(cfg, base):
        avisos.append(f"falta {proyecto}/{cfg.get('requiere', 'el comando')} en la rama descargada")
    if comprobar_secretos:
        faltan = sorted(origen for origen in (cfg.get("env") or {}).values() if not os.environ.get(origen))
        if faltan:
            avisos.append("faltan secretos: " + ", ".join(faltan))
    return "; ".join(avisos)


def avisos_proveedores(tareas):
    """No confundir catálogo vacío con una clave no configurada; no imprime valores."""
    claves = {"openrouter": "OPENROUTER_API_KEY", "groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY"}
    proveedores = set()
    for tarea in tareas:
        v = tarea.get("validacion") or {}
        posibles = set(tarea.get("proveedores") or claves)
        if v.get("tipo") == "texto_referencia":
            posibles &= set(validar.PUERTAS)
        proveedores.update(posibles)
    return [f"⚠ falta {clave}: no se puede medir con {proveedor}"
            for proveedor, clave in claves.items() if proveedor in proveedores and not os.environ.get(clave)]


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
    ap.add_argument("--publicar", action="store_true", help="escribe elegidos.json con lo que apruebe")
    ap.add_argument("--correo", action="store_true", help="manda el informe por Gmail si cambia algo o hay avisos")
    ap.add_argument("--offline", help="catálogo JSON guardado en vez de consultar la red")
    ap.add_argument("--tarea", help="ejecutar solo esta tarea (id de proyectos.json)")
    ap.add_argument("--base", default=str(RAIZ), help="carpeta con los proyectos (para pruebas de tipo comando)")
    ap.add_argument("--elegidos", default=str(ELEGIDOS), help="dónde se publica la lista")
    ap.add_argument("--sin-limite", action="store_true", help="ignora el presupuesto de proyectos.json (a mano)")
    a = ap.parse_args(argv)
    cfg = json.loads((AQUI / "proyectos.json").read_text(encoding="utf-8"))
    ruta_eleg = Path(a.elegidos)
    elegidos = json.loads(ruta_eleg.read_text(encoding="utf-8")) if ruta_eleg.exists() else {}
    elegidos.setdefault("tareas", {})
    hoy = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    avisos = []
    if a.offline:
        cat = json.loads(Path(a.offline).read_text(encoding="utf-8"))
    else:
        avisos.extend(avisos_proveedores([t for t in cfg["tareas"] if (not a.tarea or t["id"] == a.tarea) and not t.get("delegado")]))
        cat = []
        for f in (catalogo_openrouter, catalogo_groq, catalogo_gemini):
            try:
                cat += f()
            except Exception as e:  # un proveedor caído no debe parar el vigía
                avisos.append(f"⚠ {f.__name__} falló: {e}")
        if not cat:
            print("ERROR: sin catálogo; no cambio nada", file=sys.stderr)
            if a.correo:
                mandar_correo("Vigía de modelos: sin catálogo", "\n".join(avisos) or "Sin catálogo de modelos.")
            return 1
    cupo = None if a.sin_limite else dict(cfg.get("presupuesto") or {})
    vistos = {p: sum(1 for m in cat if m["proveedor"] == p) for p in ("openrouter", "groq", "gemini")}
    informe = [f"# Informe del vigía · {hoy}",
               f"{len(cat)} modelos gratuitos vistos ({', '.join(f'{p} {n}' for p, n in vistos.items())}).",
               f"Presupuesto de hoy: {', '.join(f'{p} {n}' for p, n in cupo.items()) if cupo else 'sin límite'}.\n", *avisos]
    cambios = []
    vigentes = {m["id"] for m in cat}
    for t in cfg["tareas"]:
        if a.tarea and t["id"] != a.tarea:
            continue
        informe.append(f"## {t['id']} ({t['proyecto']}) · {'+'.join(t.get('entrada', ['text']))} → {'+'.join(t.get('salida', ['text']))}")
        if t.get("delegado"):
            informe.append(f"- delegado: {t['delegado']} (aquí no se mide ni se publica nada)")
            continue
        previo = elegidos["tareas"].get(t["id"])
        if previo:  # ¿algún publicado ha desaparecido del catálogo? El proyecto tirará del siguiente
            idos = [i for i in previo["modelos"] if i not in vigentes]
            if idos and not a.offline:
                informe.append(f"- ⚠ ya no están en el catálogo gratuito: {', '.join(idos)}")
        v = t.get("validacion")
        if not v:
            for rol, m in zip(["titular", "reserva 1", "reserva 2"], elegir(cat, t)):
                informe.append(f"- {rol} (sin probar): `{m['id']}` ({m['proveedor']}, {m['puntos']})")
            informe.append("- solo informe: la tarea no tiene prueba, así que no se publica nada")
            continue
        carpeta = carpeta_validacion(v, a.base, t)
        if v.get("tipo") == "comando":
            diagnostico = diagnostico_comando(v, carpeta, t["proyecto"], comprobar_secretos=not a.offline)
        else:
            diagnostico = "" if validar.disponible(v, carpeta) else f"falta {v.get('casos', 'la prueba')}"
        if diagnostico:
            informe.append(f"- ⚠ no se puede probar ({diagnostico}): no publico nada")
            continue
        top, filas = elegir_validado(cat, t, a.base, t["id"], cupo=cupo)
        for m, r in filas:
            sin_nota = r.get("sin_cupo") or r.get("aplazado")
            if r.get("sin_cupo"):
                estado = "… sin cupo hoy"
            elif r.get("aplazado"):
                estado = f"… no evaluado ({r['error']})"
            elif not r.get("completo", True):
                estado = f"… midiendo {r.get('progreso', '')}" + (f" ({r['error']})" if r.get("error") else "")
            else:
                estado = "✔" if r.get("aprobado") else ("✘ " + r["error"] if r.get("error") else "✘")
            extra = f" · {r['segundos_lote']} s/lote" if "segundos_lote" in r else ""
            extra += f" · {', '.join(f'{k} {v}' for k, v in r['detalle'].items() if v)}" if isinstance(r.get("detalle"), dict) else ""
            extra += " · (guardado)" if r.get("de_cache") else ""
            nota = "—" if sin_nota else f"{r.get('puntuacion', 0):.3f}"
            informe.append(f"  · `{m['id']}`: {nota}{extra} {estado}")
        minimo = t.get("min_publicar", 3)
        if len(top) < minimo:
            pendientes = sum(bool(r.get("aplazado") or r.get("sin_cupo")) for _, r in filas)
            if pendientes:
                informe.append(f"- {pendientes} candidatos no evaluados por acceso o cupo; no es una nota de calidad")
            informe.append(f"- ⚠ solo {len(top)} aprobados (hacen falta {minimo}): se queda la lista anterior"
                           + (f" ({', '.join(previo['modelos'])})" if previo else " (no hay ninguna)"))
            continue
        ids = [m["id"] for m, _ in top]
        for rol, (m, r) in zip(["titular", "reserva 1", "reserva 2"], top):
            informe.append(f"- {rol}: `{m['id']}` ({m['proveedor']}, nota {r['puntuacion']:.3f})")
        if not previo or previo["modelos"] != ids:
            cambios.append(f"{t['id']}: {', '.join(ids)}" + (f" (antes: {', '.join(previo['modelos'])})" if previo else ""))
        elegidos["tareas"][t["id"]] = {"proyecto": t["proyecto"], "modelos": ids, "probado": hoy,
                                       "notas": {m["id"]: r["puntuacion"] for m, r in top}}
    if cambios:
        informe.append("\n## Cambios\n" + "\n".join(f"- {c}" for c in cambios))
    if cupo is not None:
        informe.append(f"\nQueda del presupuesto: {', '.join(f'{p} {n}' for p, n in cupo.items())}.")
    if a.publicar:
        elegidos["_leeme"] = ("Modelos elegidos por el vigía de dhexen/modelos. Por tarea, «modelos» va en orden: "
                              "titular y reservas. Si una tarea no consigue 3 aprobados, se queda su lista anterior.")
        elegidos["actualizado"] = hoy
        ruta_eleg.write_text(json.dumps(elegidos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        informe.append(f"\n(publicado en {ruta_eleg.name})")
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
