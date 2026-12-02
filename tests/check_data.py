#!/usr/bin/env python3
"""
Valida los datos generados y los enlaces del sitio compilado.

    python3 tests/check_data.py          # usa public/data y dist/
Sale con código 1 si encuentra problemas.
"""
import glob
import html
import json
import os
import re
import sys
from urllib.parse import unquote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "public", "data")
DIST = os.path.join(ROOT, "dist")
BASE = "/" + os.environ.get("BASE_PATH", "/").strip("/") + "/"
BASE = "/" if BASE == "//" else BASE
problems = []


def load(p):
    with open(os.path.join(D, p), encoding="utf-8") as f:
        return json.load(f)


# --- Datos históricos ---------------------------------------------------
meta = load("meta.json")
for d in meta["drivers"]:
    if not os.path.exists(os.path.join(D, "d", f"{d[0]}.json")):
        problems.append(f"falta la ficha del piloto {d[0]}")
for c in meta["circuits"]:
    if not os.path.exists(os.path.join(D, "c", f"{c[0]}.json")):
        problems.append(f"falta el circuito {c[0]}")
for r in meta["races"]:
    if r[4] and not os.path.exists(os.path.join(D, "r", f"{r[0]}-{r[1]}.json")):
        problems.append(f"falta la carrera {r[0]}-{r[1]}")

# Valores conocidos (si cambian, algo se rompió en el procesamiento)
known = {"senna": (41, 3), "fangio": (24, 5), "michael_schumacher": (91, 7), "prost": (51, 4)}
by_ref = {d[0]: d for d in meta["drivers"]}
for ref, (wins, titles) in known.items():
    d = by_ref.get(ref)
    if not d or d[7] != wins or d[10] != titles:
        problems.append(f"{ref}: se esperaban {wins} victorias y {titles} títulos, hay {d and (d[7], d[10])}")

# --- Fotos y resúmenes (Wikipedia) ----------------------------------------
top = sorted(meta["drivers"], key=lambda d: -d[7])[:40]
sin_foto = [d[1] for d in top if not load(f"d/{d[0]}.json").get("img")]
if len(sin_foto) > 3:
    problems.append(f"{len(sin_foto)} de los 40 pilotos con más victorias sin foto: {sin_foto}")
for c in meta["circuits"]:
    img = load(f"c/{c[0]}.json").get("img") or {}
    if "logo" in (img.get("page") or "").lower():
        problems.append(f"circuito {c[0]}: la imagen es un logo")
    if img and not img.get("license"):
        problems.append(f"circuito {c[0]}: imagen sin licencia")

# --- Telemetría -----------------------------------------------------------
no_tel = alt = laps = 0
idx_path = os.path.join(D, "t", "index.json")
if os.path.exists(idx_path):
    for it in load("t/index.json"):
        for s in it["s"]:
            d = load(f"t/{it['y']}-{it['rd']}-{s}.json")
            tag = f"{it['y']} {it['gp']} {s}"
            for x in d["drivers"]:
                if not x.get("r"):
                    problems.append(f"{tag} {x['c']}: sin ficha de piloto")
            if s != "Q":
                for x in d["drivers"]:
                    if not x["st"]:
                        problems.append(f"{tag} {x['c']}: sin stints")
                continue
            lens = sorted(x["tel"]["len"] for x in d["drivers"] if x["tel"])
            med = lens[len(lens) // 2]
            for x in d["drivers"]:
                laps += 1
                lap = x["lap"]
                secs = [lap["s1"], lap["s2"], lap["s3"]]
                if all(secs) and abs(sum(secs) - lap["t"]) > 0.5:
                    problems.append(f"{tag} {x['c']}: los sectores no suman el tiempo de vuelta")
                if not x["tel"]:
                    no_tel += 1
                    continue
                t = x["tel"]
                if any(len(t[k]) != len(t["v"]) for k in ("t", "thr", "brk", "g", "drs")):
                    problems.append(f"{tag} {x['c']}: canales de distinto largo")
                if abs(t["len"] - med) > med * 0.04:
                    problems.append(f"{tag} {x['c']}: largo de vuelta atípico ({t['len']} m vs {med} m)")
                end = [v for v in t["t"] if v is not None][-1] / 1000
                ref = x["tl"]["t"] if x.get("tl") else lap["t"]
                if abs(end - ref) > 1.0:
                    problems.append(f"{tag} {x['c']}: la telemetría dura {end:.1f}s y la vuelta {ref}s")
                if x.get("tl"):
                    alt += 1
                vmax = max(v for v in t["v"] if v is not None)
                if not 180 < vmax < 380:
                    problems.append(f"{tag} {x['c']}: velocidad máxima {vmax}")

# --- Enlaces del sitio compilado -----------------------------------------
pages = glob.glob(os.path.join(DIST, "**", "*.html"), recursive=True)
links = 0
for p in pages:
    with open(p, encoding="utf-8") as f:
        for h in re.findall(r'href="([^"#]+)"', f.read()):
            h = html.unescape(h)
            if h.startswith(("http", "mailto:", "data:")):
                continue
            links += 1
            rel = unquote(urlparse(h).path)
            if BASE != "/" and rel.startswith(BASE):
                rel = "/" + rel[len(BASE):].lstrip("/")
            path = DIST + rel
            if not (os.path.isfile(path) or os.path.isfile(path.rstrip("/") + "/index.html")):
                problems.append(f"enlace roto {h} en {os.path.relpath(p, DIST)}")

print(f"Pilotos {len(meta['drivers'])} · circuitos {len(meta['circuits'])} · "
      f"carreras con vueltas {sum(1 for r in meta['races'] if r[4])}")
print(f"Telemetría: {laps} vueltas de clasificación · {no_tel} sin telemetría en el origen · {alt} con vuelta sustituta")
print(f"Sitio: {len(pages)} páginas · {links} enlaces internos")
if not pages:
    print("(no hay dist/: corré `npm run build` para revisar los enlaces)")
if problems:
    print(f"\n{len(problems)} problemas:")
    for p in problems[:50]:
        print("  -", p)
    sys.exit(1)
print("\nOK: sin problemas")
