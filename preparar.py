#!/usr/bin/env python3
"""Descarga e instala los proyectos cuya prueba es un comando (sección `repos` de proyectos.json), para que
vigia.py los mida con su propio código y su propia base. Lo lanza la Action antes del vigía:

  python3 preparar.py --base proyectos            # todos los que hagan falta
  python3 preparar.py --base proyectos --tarea X  # solo los de esa tarea

Los repos son privados: se descargan con PROYECTOS_TOKEN (token de GitHub de solo lectura, «Contents: read»).
Sin token no se descarga nada y el vigía dirá «no se puede probar» en esas tareas; no es un error.
Los registros de este repo son públicos: aquí no se imprime nunca la URL (lleva el token) ni la salida de
git o de npm, solo si ha ido bien y, si no, el código de salida.
"""
import argparse, json, os, subprocess, sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def necesarios(cfg, tarea=None):
    """Los proyectos (claves de `repos`) que hacen falta: los de las tareas con prueba de tipo comando."""
    out = []
    for t in cfg["tareas"]:
        if tarea and t["id"] != tarea:
            continue
        if t.get("delegado") or (t.get("validacion") or {}).get("tipo") != "comando":
            continue
        if t["proyecto"] in cfg.get("repos", {}) and t["proyecto"] not in out:
            out.append(t["proyecto"])
    return out


def corre(cmd, cwd=None, shell=False):
    """Ejecuta sin enseñar nada de lo que diga (puede llevar el token o datos del proyecto)."""
    return subprocess.run(cmd, cwd=cwd, shell=shell, capture_output=True, text=True).returncode


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="proyectos", help="dónde se dejan los proyectos")
    ap.add_argument("--tarea", help="solo los de esta tarea")
    a = ap.parse_args(argv)
    cfg = json.loads((AQUI / "proyectos.json").read_text(encoding="utf-8"))
    claves = necesarios(cfg, a.tarea)
    token = os.environ.get("PROYECTOS_TOKEN", "")
    if not claves:
        print("Ningún proyecto que descargar.")
        return 0
    if not token:
        print(f"Sin PROYECTOS_TOKEN: no descargo {', '.join(claves)} (sus tareas saldrán como «no se puede probar»).")
        return 0
    base = Path(a.base)
    base.mkdir(parents=True, exist_ok=True)
    for clave in claves:
        r = cfg["repos"][clave]
        destino = base / clave
        if destino.exists():
            print(f"{clave}: ya está")
            continue
        url = f"https://x-access-token:{token}@github.com/{r['github']}.git"
        c = corre(["git", "clone", "--quiet", "--depth", "1", "--branch", r.get("rama", "main"), url, str(destino)])
        if c:
            print(f"⚠ {clave}: no se ha podido descargar {r['github']} (git, código {c}): ¿el token tiene acceso?")
            continue
        corre(["git", "remote", "set-url", "origin", f"https://github.com/{r['github']}.git"], cwd=destino)  # fuera el token
        if r.get("instalar"):
            c = corre(r["instalar"], cwd=destino, shell=True)
            if c:
                print(f"⚠ {clave}: descargado, pero «{r['instalar']}» ha fallado (código {c})")
                continue
        print(f"{clave}: listo ({r['github']}@{r.get('rama', 'main')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
