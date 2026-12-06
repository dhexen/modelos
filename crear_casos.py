#!/usr/bin/env python3
"""Crea el fichero de casos para la validación `texto_referencia` a partir de dos ficheros.

  python3 crear_casos.py --en ep1.en.srt --es ep1.es.srt --salida RUTA/traduccion-en-es.json
  python3 crear_casos.py --en en.txt --es es.txt --salida ...    # texto plano, una frase por línea

SRT/VTT: se empareja cada línea inglesa con la española que más se solapa en el tiempo (los dos
subtítulos deben ser del mismo vídeo). Texto plano: debe haber las mismas líneas en los dos.
Se descartan las parejas dudosas (muy desiguales en longitud) y se avisa de cuántas.
"""
import argparse, json, re, sys
from pathlib import Path

TIEMPO = re.compile(r"(?:(\d+):)?(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(?:(\d+):)?(\d{2}):(\d{2})[,.](\d{1,3})")


def seg(h, m, s, ms):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def leer_subs(texto):
    out = []
    for bloque in re.split(r"\n\s*\n", texto.replace("\r", "")):
        lineas = bloque.strip().split("\n")
        for i, l in enumerate(lineas):
            m = TIEMPO.search(l)
            if m:
                g = m.groups()
                t = " ".join(re.sub(r"<[^>]+>|\{[^}]*\}", "", x).strip() for x in lineas[i + 1:]).strip()
                if t:
                    out.append((seg(*g[0:4]), seg(*g[4:8]), re.sub(r"\s+", " ", t)))
                break
    return out


def emparejar_subs(en, es):
    pares = []
    for a, b, t in en:
        mejor, sol = None, 0.0
        for c, d, u in es:
            if c > b:
                break
            s = min(b, d) - max(a, c)
            if s > sol:
                mejor, sol = u, s
        if mejor and sol >= 0.5 * (b - a):
            pares.append({"entrada": t, "esperado": mejor})
    return pares


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--en", required=True); ap.add_argument("--es", required=True)
    ap.add_argument("--salida", default=str(Path(__file__).resolve().parent.parent / "dhexen__ani-web-arr" / "validacion" / "traduccion-en-es.json"),
                    help="por defecto, la ruta que lee el vigía para ani-web")
    ap.add_argument("--max", type=int, default=400, help="máximo de frases (defecto 400)")
    a = ap.parse_args()
    t_en, t_es = Path(a.en).read_text(errors="ignore"), Path(a.es).read_text(errors="ignore")
    if TIEMPO.search(t_en) and TIEMPO.search(t_es):
        pares = emparejar_subs(sorted(leer_subs(t_en)), sorted(leer_subs(t_es)))
    else:
        e, s = [l.strip() for l in t_en.splitlines() if l.strip()], [l.strip() for l in t_es.splitlines() if l.strip()]
        if len(e) != len(s):
            sys.exit(f"ERROR: {len(e)} líneas en inglés y {len(s)} en español: deben coincidir")
        pares = [{"entrada": x, "esperado": y} for x, y in zip(e, s)]
    buenos = [p for p in pares if 0.4 <= len(p["esperado"]) / max(1, len(p["entrada"])) <= 2.5]
    print(f"{len(pares)} parejas, {len(pares) - len(buenos)} descartadas por longitudes muy desiguales")
    buenos = buenos[:a.max]
    if len(buenos) < 50:
        print("AVISO: menos de 50 frases; la prueba será poco fiable", file=sys.stderr)
    Path(a.salida).parent.mkdir(parents=True, exist_ok=True)
    Path(a.salida).write_text(json.dumps(buenos, ensure_ascii=False, indent=1) + "\n")
    print(f"→ {a.salida} ({len(buenos)} frases)")


if __name__ == "__main__":
    main()
