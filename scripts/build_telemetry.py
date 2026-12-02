#!/usr/bin/env python3
"""
Telemetría 2018+ desde TracingInsights-Archive (datos públicos de FastF1, Apache-2.0):
https://github.com/TracingInsights-Archive

No clona los repos (16-20 GB por temporada): por cada GP descarga sólo
  - Clasificación: laptimes.json de cada piloto + telemetría de su vuelta más rápida
  - Carrera: laptimes.json de cada piloto (estrategia, neumáticos, trampas de velocidad)
y guarda una versión reducida en public/data/t/. Los archivos crudos no se guardan.

Uso:
    python3 scripts/build_telemetry.py                 # todas las temporadas 2018+
    python3 scripts/build_telemetry.py 2024 2025       # sólo esas temporadas
    python3 scripts/build_telemetry.py 2025 --gp Italian   # filtra por nombre de GP
    python3 scripts/build_telemetry.py --force         # regenera aunque ya exista

Requiere haber corrido antes scripts/build_data.py (usa los JSON de carreras
para asociar cada GP con su ronda y cada código de piloto con su ficha).
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "public", "data")
OUT = os.path.join(DATA, "t")
OWNER = "TracingInsights-Archive"
RAW = f"https://raw.githubusercontent.com/{OWNER}"
API = f"https://api.github.com/repos/{OWNER}"
STEP_M = 10  # resolución de la telemetría remuestreada (metros)
UA = {"User-Agent": "telemetria-build/1.0"}

stats = {"bytes": 0, "files": 0}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def gh_token():
    """Token de gh (si existe) sólo para listar carpetas en api.github.com."""
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


TOKEN = gh_token()


def get(url, api=False, tries=4):
    headers = dict(UA)
    if api and TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                data = r.read()
                stats["bytes"] += len(data)
                stats["files"] += 1
                return json.loads(data)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if i == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if i == tries - 1:
                raise
        time.sleep(1.5 * (i + 1))


def q(path):
    return urllib.parse.quote(path)


def ls(year, path=""):
    items = get(f"{API}/{year}/contents/{q(path)}", api=True) or []
    return [(it["type"], it["name"]) for it in items if isinstance(it, dict)]


def raw(year, path):
    return get(f"{RAW}/{year}/main/{q(path)}")


def norm(s):
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace("grand prix", "").split())


def num(v):
    if v is None or v == "None" or v == "":
        return None
    try:
        f = float(v)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def r1(v, nd=1):
    return None if v is None else round(v, nd)


# ---------------------------------------------------------------------------
# Remuestreo por distancia


def resample(tel):
    """Telemetría cruda -> arrays cada STEP_M metros (interpolación lineal)."""
    d = [num(x) for x in tel.get("distance", [])]
    if max((x for x in d if x is not None), default=0) < 1000:
        # Algunos archivos traen la distancia en cero: se reconstruye
        # integrando velocidad (km/h) en el tiempo, como hace FastF1.
        ts = [num(x) for x in tel.get("time", [])]
        vs = [num(x) for x in tel.get("speed", [])]
        d, acc = [], 0.0
        for i, (t, v) in enumerate(zip(ts, vs)):
            if i and t is not None and v is not None and ts[i - 1] is not None:
                acc += v / 3.6 * (t - ts[i - 1])
            d.append(acc if t is not None and v is not None else None)
    idx = [i for i, x in enumerate(d) if x is not None]
    if len(idx) < 50:
        return None
    dist = [d[i] for i in idx]
    total = dist[-1]
    grid = [k * STEP_M for k in range(int(total // STEP_M) + 1)]

    def series(key, nd=0, step=False):
        src = [num(tel[key][i]) if key in tel else None for i in idx]
        out = []
        j = 0
        for g in grid:
            while j < len(dist) - 2 and dist[j + 1] < g:
                j += 1
            a, b = src[j], src[j + 1]
            if a is None or b is None:
                v = a if a is not None else b
            elif step:
                v = a if g - dist[j] < dist[j + 1] - g else b
            else:
                span = dist[j + 1] - dist[j]
                w = 0 if span <= 0 else min(1, max(0, (g - dist[j]) / span))
                v = a + (b - a) * w
            out.append(None if v is None else (round(v, nd) if nd else int(round(v))))
        return out

    t = series("time", 3)
    return {
        "len": round(total),
        "t": [None if x is None else int(round(x * 1000)) for x in t],  # ms desde el inicio de la vuelta
        "v": series("speed"),
        "thr": series("throttle"),
        "brk": [1 if (x or 0) > 0 else 0 for x in series("brake", step=True)],
        "g": series("gear", step=True),
        "drs": [1 if (x or 0) >= 10 else 0 for x in series("drs", step=True)],
        "x": series("x"),
        "y": series("y"),
    }


# ---------------------------------------------------------------------------


def load_races():
    """Índice (año, nombre normalizado) -> ronda, y códigos de piloto por carrera."""
    meta = json.load(open(os.path.join(DATA, "meta.json"), encoding="utf-8"))
    by_year = {}
    for y, rd, name, circ, has in meta["races"]:
        by_year.setdefault(y, []).append((rd, name, circ))
    return meta, by_year


_season_codes = {}


def driver_map(y, rd):
    """Código de 3 letras -> ficha. Usa todas las carreras de la temporada,
    porque un piloto puede clasificar y no figurar en la carrera."""
    if y not in _season_codes:
        out = {}
        for name in sorted(os.listdir(os.path.join(DATA, "r"))):
            if not name.startswith(f"{y}-"):
                continue
            r = json.load(open(os.path.join(DATA, "r", name), encoding="utf-8"))
            for d in r["drivers"]:
                if d["c"]:
                    out.setdefault(d["c"], {"ref": d["r"], "nm": d["nm"]})
        _season_codes[y] = out
    m = dict(_season_codes[y])
    path = os.path.join(DATA, "r", f"{y}-{rd}.json")
    if os.path.exists(path):
        r = json.load(open(path, encoding="utf-8"))
        m.update({d["c"]: {"ref": d["r"], "nm": d["nm"]} for d in r["drivers"] if d["c"]})
    return m


def match_round(year, folder, by_year):
    target = norm(folder)
    for rd, name, circ in by_year.get(year, []):
        if norm(name) == target:
            return rd, name, circ
    for rd, name, circ in by_year.get(year, []):
        a, b = norm(name), target
        if a in b or b in a:
            return rd, name, circ
    return None


def laps_of(lt):
    """laptimes.json (columnas) -> lista de vueltas (dict)."""
    n = len(lt.get("lap", []))
    rows = []
    for i in range(n):
        def c(k):
            v = lt.get(k)
            return v[i] if v and i < len(v) else None
        rows.append({
            "lap": int(c("lap")),
            "t": num(c("time")),
            "s1": num(c("s1")), "s2": num(c("s2")), "s3": num(c("s3")),
            "vi1": num(c("vi1")), "vi2": num(c("vi2")), "vfl": num(c("vfl")), "vst": num(c("vst")),
            "cmp": c("compound") if c("compound") not in (None, "None", "nan") else None,
            "stint": num(c("stint")), "life": num(c("life")), "fresh": c("fresh"),
            "pos": num(c("pos")), "pin": num(c("pin")) is not None, "pout": num(c("pout")) is not None,
            "del": c("del") is True, "qs": c("qs"), "ok": c("iacc"),
        })
    return rows


def team_info(year, folder, session):
    info = raw(year, f"{folder}/{session}/drivers.json") or {}
    return {d["driver"]: d for d in info.get("drivers", [])}


def build_quali(year, folder, rd, gp, circ, codes, force):
    out_path = os.path.join(OUT, f"{year}-{rd}-Q.json")
    if os.path.exists(out_path) and not force:
        return "existe"
    sess = "Qualifying"
    entries = [n for t, n in ls(year, f"{folder}/{sess}") if t == "dir"]
    if not entries:
        return "sin datos"
    teams = team_info(year, folder, sess)
    corners = raw(year, f"{folder}/{sess}/corners.json") or {}

    def plausible(l):
        """Descarta vueltas cuyo tiempo no cuadra con la suma de sectores (vueltas incompletas)."""
        secs = [l["s1"], l["s2"], l["s3"]]
        return not all(secs) or abs(sum(secs) - l["t"]) <= 0.5

    def one(code, expected_len=None):
        lt = raw(year, f"{folder}/{sess}/{code}/laptimes.json")
        if not lt:
            return None
        laps = [l for l in laps_of(lt) if l["t"] and not l["del"] and plausible(l)]
        if not laps:
            return None
        laps.sort(key=lambda l: l["t"])
        # La telemetría a veces viene cortada en el origen: se valida que el
        # tiempo registrado coincida con el de la vuelta; si no, se prueba la siguiente.
        rs, used = None, None
        dropped = set()
        for cand in laps[:6]:
            tel = raw(year, f"{folder}/{sess}/{code}/{cand['lap']}_tel.json")
            tel = tel.get("tel", tel) if isinstance(tel, dict) else None
            r = resample(tel) if tel else None
            end = next((x for x in reversed(r["t"]) if x is not None), None) if r else None
            ok_len = expected_len is None or abs(r["len"] - expected_len) <= expected_len * 0.04 if r else False
            if r and end and r["len"] > 1500 and abs(end / 1000 - cand["t"]) <= 1.0 and ok_len:
                rs, used = r, cand
                break
            # Sin sectores completos y sin telemetría que la confirme: no es una vuelta real
            if not all((cand["s1"], cand["s2"], cand["s3"])):
                dropped.add(cand["lap"])
        laps = [l for l in laps if l["lap"] not in dropped]
        if not laps:
            return None
        best = laps[0]
        ti = teams.get(code, {})
        who = codes.get(code, {})
        top = [l for l in laps if l["vst"]]
        return {
            "c": code,
            "r": who.get("ref"),
            "nm": who.get("nm") or f"{ti.get('fn', '')} {ti.get('ln', '')}".strip() or code,
            "tm": ti.get("team"),
            "col": ti.get("tc"),
            "lap": {
                "n": best["lap"], "t": r1(best["t"], 3), "s1": r1(best["s1"], 3), "s2": r1(best["s2"], 3), "s3": r1(best["s3"], 3),
                "vi1": best["vi1"], "vi2": best["vi2"], "vfl": best["vfl"], "vst": best["vst"], "cmp": best["cmp"],
                "life": best["life"], "qs": best["qs"],
            },
            # mejores sectores de toda la sesión (para la vuelta ideal)
            "bs": [min((l[k] for l in laps if l[k]), default=None) for k in ("s1", "s2", "s3")],
            "vmax": max((l["vst"] for l in top), default=None),
            "tel": rs,
            # vuelta de la que sale la telemetría, si no es la más rápida
            "tl": {"n": used["lap"], "t": r1(used["t"], 3)} if used and used is not best else None,
        }

    with ThreadPoolExecutor(6) as ex:
        drivers = [d for d in ex.map(one, entries) if d]
    if not any(d["tel"] for d in drivers):
        return "sin telemetría"
    # Segunda pasada: quien tenga un largo de vuelta atípico (distancia mal medida)
    # vuelve a buscar una vuelta cuyo largo coincida con el del resto de la grilla
    lens = sorted(d["tel"]["len"] for d in drivers if d["tel"])
    med = lens[len(lens) // 2]
    odd = [d["c"] for d in drivers if d["tel"] and abs(d["tel"]["len"] - med) > med * 0.04]
    if odd:
        with ThreadPoolExecutor(6) as ex:
            redo = {d["c"]: d for d in ex.map(lambda c: one(c, med), odd) if d}
        drivers = [redo.get(d["c"], d) for d in drivers]
    drivers.sort(key=lambda d: d["lap"]["t"])
    pole = next(d["tel"] for d in drivers if d["tel"])
    # El trazado (x, y) sólo una vez, del más rápido con telemetría
    track = {"x": pole["x"], "y": pole["y"]}
    for d in drivers:
        if d["tel"]:
            del d["tel"]["x"], d["tel"]["y"]
    data = {
        "y": year, "rd": rd, "gp": gp, "c": circ, "s": "Q", "step": STEP_M,
        "track": track,
        "corners": [
            {"n": n, "x": round(x), "y": round(y)}
            for n, x, y in zip(corners.get("CornerNumber", []), corners.get("X", []), corners.get("Y", []))
        ],
        "drivers": drivers,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    return f"{len(drivers)} pilotos"


def build_race(year, folder, rd, gp, circ, codes, force):
    out_path = os.path.join(OUT, f"{year}-{rd}-R.json")
    if os.path.exists(out_path) and not force:
        return "existe"
    sess = "Race"
    entries = [n for t, n in ls(year, f"{folder}/{sess}") if t == "dir"]
    if not entries:
        return "sin datos"
    teams = team_info(year, folder, sess)

    def one(code):
        lt = raw(year, f"{folder}/{sess}/{code}/laptimes.json")
        if not lt:
            return None
        laps = laps_of(lt)
        if not laps:
            return None
        # stints: compuesto, vuelta inicial/final, vida al comenzar
        stints = []
        for l in laps:
            if not stints or (l["stint"] is not None and l["stint"] != stints[-1]["n"]):
                stints.append({"n": l["stint"], "cmp": l["cmp"], "a": l["lap"], "b": l["lap"],
                               "life0": l["life"], "new": l["fresh"] is True})
            else:
                stints[-1]["b"] = l["lap"]
                if not stints[-1]["cmp"] and l["cmp"]:
                    stints[-1]["cmp"] = l["cmp"]
        ti = teams.get(code, {})
        who = codes.get(code, {})
        vst = [l["vst"] for l in laps if l["vst"]]
        return {
            "c": code, "r": who.get("ref"),
            "nm": who.get("nm") or f"{ti.get('fn', '')} {ti.get('ln', '')}".strip() or code,
            "tm": ti.get("team"), "col": ti.get("tc"),
            "st": [{k: s[k] for k in ("cmp", "a", "b", "life0", "new")} for s in stints],
            # por vuelta: [tiempo s, vida neumático, s1, s2, s3, trampa de velocidad, pit in/out]
            "laps": [[r1(l["t"], 3), l["life"], r1(l["s1"], 3), r1(l["s2"], 3), r1(l["s3"], 3), l["vst"],
                      1 if (l["pin"] or l["pout"]) else 0] for l in laps],
            "vmax": max(vst) if vst else None,
            "pos": laps[-1]["pos"],
        }

    with ThreadPoolExecutor(6) as ex:
        drivers = [d for d in ex.map(one, entries) if d]
    if not drivers:
        return "sin vueltas"
    drivers.sort(key=lambda d: (d["pos"] is None, d["pos"] or 99))
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"y": year, "rd": rd, "gp": gp, "c": circ, "s": "R", "drivers": drivers},
                  f, ensure_ascii=False, separators=(",", ":"))
    return f"{len(drivers)} pilotos"


def write_index():
    idx = {}
    for name in sorted(os.listdir(OUT)):
        if not name.endswith(".json") or name == "index.json":
            continue
        y, rd, s = name[:-5].split("-")
        with open(os.path.join(OUT, name), encoding="utf-8") as f:
            d = json.load(f)
        key = f"{y}-{rd}"
        e = idx.setdefault(key, {"y": int(y), "rd": int(rd), "gp": d["gp"], "c": d["c"], "s": []})
        e["s"].append(s)
    items = sorted(idx.values(), key=lambda e: (e["y"], e["rd"]))
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, separators=(",", ":"))
    return len(items)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("years", nargs="*", type=int)
    ap.add_argument("--gp", help="filtra GPs cuyo nombre contenga este texto")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-race", action="store_true", help="omite la carrera (sólo clasificación)")
    ap.add_argument("--relink", action="store_true",
                    help="sólo re-asocia códigos de piloto con sus fichas en los archivos existentes (sin descargar)")
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    meta, by_year = load_races()
    if args.relink:
        fixed = 0
        for name in os.listdir(OUT):
            if name == "index.json" or not name.endswith(".json"):
                continue
            path = os.path.join(OUT, name)
            d = json.load(open(path, encoding="utf-8"))
            codes = driver_map(d["y"], d["rd"])
            changed = False
            for x in d["drivers"]:
                if not x.get("r") and x["c"] in codes:
                    x["r"], x["nm"] = codes[x["c"]]["ref"], codes[x["c"]]["nm"]
                    changed = True
                    fixed += 1
            if changed:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
        log(f"OK: {fixed} pilotos re-asociados")
        return
    years = args.years or [y for y in range(2018, max(meta["seasons"]) + 1)]
    t0 = time.time()
    for year in years:
        folders = [n for t, n in ls(year) if t == "dir" and "Grand Prix" in n]
        log(f"== {year}: {len(folders)} GPs en el repo")
        for folder in folders:
            if args.gp and args.gp.lower() not in folder.lower():
                continue
            m = match_round(year, folder, by_year)
            if not m:
                log(f"   {folder}: sin coincidencia en el calendario, se omite")
                continue
            rd, gp, circ = m
            codes = driver_map(year, rd)
            try:
                q_res = build_quali(year, folder, rd, gp, circ, codes, args.force)
                r_res = "omitida" if args.no_race else build_race(year, folder, rd, gp, circ, codes, args.force)
            except Exception as e:  # sigue con el próximo GP
                q_res = r_res = f"error: {e}"
            log(f"   R{rd:>2} {gp}: clasificación {q_res} · carrera {r_res}"
                f"  [{stats['bytes'] / 1e6:.0f} MB descargados, {time.time() - t0:.0f}s]")
    n = write_index()
    size = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    log(f"OK: {n} GPs con telemetría · {size / 1e6:.1f} MB en public/data/t · "
        f"{stats['bytes'] / 1e6:.0f} MB descargados en {stats['files']} archivos")


if __name__ == "__main__":
    main()
