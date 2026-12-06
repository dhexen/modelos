#!/usr/bin/env python3
"""Detecta en qué proyectos hermanos se usa IA y dónde se fija el modelo.

Uso: python3 inventario.py [carpeta_con_proyectos]   (por defecto, la carpeta padre)
Escribe inventario.json y lo imprime resumido. Solo lee, nunca modifica proyectos.
"""
import json, re, sys
from pathlib import Path

PROVEEDORES = {
    "openrouter": re.compile(r"openrouter|:free\b", re.I),
    "groq": re.compile(r"\bgroq", re.I),
    "gemini": re.compile(r"gemini|genai", re.I),
    "anthropic": re.compile(r"anthropic|claude-", re.I),
    "openai": re.compile(r"api\.openai|openai/gpt", re.I),
    "ollama": re.compile(r"ollama", re.I),
}
MODELO = re.compile(r"\b(?:[\w.-]+/)?(?:gpt-oss|gemini|nemotron|llama|qwen|mistral|deepseek|gemma|claude)[\w.:/-]*", re.I)
EXT = {".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".example", ".env", ".yaml", ".yml"}
SALTAR = {"node_modules", ".git", "__pycache__", "dist", "build", ".next"}


def ficheros(raiz: Path):
    for p in raiz.rglob("*"):
        if p.is_file() and not (SALTAR & set(p.parts)) and (p.suffix in EXT or p.name.startswith(".env")):
            if p.stat().st_size < 400_000 and p.name != "package-lock.json":
                yield p


def escanear(raiz: Path) -> dict:
    res = {}
    for p in ficheros(raiz):
        try:
            txt = p.read_text(errors="ignore")
        except OSError:
            continue
        provs = sorted(k for k, rx in PROVEEDORES.items() if rx.search(txt))
        modelos = sorted({m.rstrip(".,;:'\")") for m in MODELO.findall(txt)})
        if provs and modelos:
            res[str(p.relative_to(raiz))] = {"proveedores": provs, "modelos": modelos[:12]}
    return res


def main(argv):
    base = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent
    inv = {}
    for d in sorted(base.iterdir()):
        if d.is_dir() and d.name.startswith("dhexen__") and not d.name.endswith("__tablero") and d.name != "dhexen__modelos":
            r = escanear(d)
            if r:
                inv[d.name] = r
    Path(__file__).with_name("inventario.json").write_text(json.dumps(inv, indent=2, ensure_ascii=False) + "\n")
    for proy, fs in inv.items():
        provs = sorted({x for f in fs.values() for x in f["proveedores"]})
        print(f"{proy}: {len(fs)} ficheros con modelos · proveedores: {', '.join(provs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
