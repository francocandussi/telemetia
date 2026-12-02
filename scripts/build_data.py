#!/usr/bin/env python3
"""
Genera los JSON estáticos de Telemetria a partir del volcado CSV de Jolpica F1
(sucesor de la Ergast API). Uso:

    python3 scripts/build_data.py              # descarga el volcado y genera public/data
    python3 scripts/build_data.py --csv DIR    # usa CSVs ya descomprimidos en DIR

Salida (public/data):
    meta.json           índice liviano de pilotos, circuitos y temporadas
    d/<ref>.json        detalle por piloto (temporadas + cada carrera)
    c/<ref>.json        detalle por circuito (cada edición del GP)
"""
import argparse
import csv
import io
import json
import os
import shutil
import sys
import urllib.request
import zipfile
from collections import defaultdict
from datetime import date
from statistics import median, pstdev

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public", "data")
DUMP_URL = "https://api.jolpi.ca/data/dumps/download/delayed/?dump_type=csv"
CACHE = os.path.join(ROOT, ".cache", "jolpica-csv")

# Sistema de puntos actual (2010+) para comparar eras con la misma vara.
MODERN_POINTS = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
QUALI_TYPES = {"QB", "QA", "QO", "Q1", "Q2", "Q3"}
STATUS_DNS = "30"


def log(*a):
    print(*a, file=sys.stderr)


def fetch_dump():
    os.makedirs(CACHE, exist_ok=True)
    log("Descargando volcado de Jolpica…")
    req = urllib.request.Request(DUMP_URL, headers={"User-Agent": "telemetria-build/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            name = os.path.basename(info.filename)
            if not name.endswith(".csv"):
                continue
            with z.open(info) as src, open(os.path.join(CACHE, name), "wb") as dst:
                shutil.copyfileobj(src, dst)
    return CACHE


def read(d, name):
    with open(os.path.join(d, f"formula_one_{name}.csv"), newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def to_ms(t):
    """'01:33:29.606' | '00:01:16.29' -> milisegundos (int) o None."""
    if not t:
        return None
    try:
        parts = t.split(":")
        secs = 0.0
        for p in parts:
            secs = secs * 60 + float(p)
        return int(round(secs * 1000))
    except ValueError:
        return None


def num(v, cast=int):
    if v in ("", None):
        return None
    try:
        return cast(v)
    except ValueError:
        return None


def age_at(dob, when):
    if not dob:
        return None
    b, w = date.fromisoformat(dob), date.fromisoformat(when)
    return w.year - b.year - ((w.month, w.day) < (b.month, b.day))


def firsts(events, dob):
    """Hitos con fecha y edad: debut, primera pole, primer podio, primera y última victoria."""
    ev = sorted(events, key=lambda e: (e[0], e[4]))

    def pick(pred, last=False):
        xs = [e for e in ev if pred(e)]
        if not xs:
            return None
        e = xs[-1] if last else xs[0]
        return {"dt": e[0], "gp": e[1], "c": e[2], "y": e[3], "rd": e[4], "age": age_at(dob, e[0])}

    return {
        "debut": pick(lambda e: e[6]),
        "pole": pick(lambda e: e[7]),
        "podium": pick(lambda e: e[5] is not None and e[5] <= 3),
        "win": pick(lambda e: e[5] == 1),
        "lastWin": pick(lambda e: e[5] == 1, last=True),
        "last": pick(lambda e: e[6], last=True),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help="directorio con los CSV ya descomprimidos")
    args = ap.parse_args()
    d = args.csv or fetch_dump()

    seasons = {r["id"]: int(r["year"]) for r in read(d, "season")}
    circuits = {r["id"]: r for r in read(d, "circuit")}
    drivers = {r["id"]: r for r in read(d, "driver")}
    teams = {r["id"]: r for r in read(d, "team")}
    teamdrivers = {r["id"]: r for r in read(d, "teamdriver")}
    rounds = {r["id"]: r for r in read(d, "round") if r["is_cancelled"] != "t"}
    roundentries = {r["id"]: r for r in read(d, "roundentry")}

    sessions = {}
    for s in read(d, "session"):
        if s["round_id"] in rounds and s["is_cancelled"] != "t":
            sessions[s["id"]] = s

    # --- entradas de sesión ------------------------------------------------
    race_entries = defaultdict(list)    # round_id -> [entry]
    sprint_points = defaultdict(float)  # (driver_id, year) -> pts de sprint
    quali_entries = defaultdict(list)   # round_id -> [(type, entry)]
    entry_session = {}                  # session_entry_id -> session
    entry_driver = {}                   # session_entry_id -> driver_id

    def team_of(re_id):
        td = teamdrivers[roundentries[re_id]["team_driver_id"]]
        return td["driver_id"], td["team_id"]

    for e in read(d, "sessionentry"):
        s = sessions.get(e["session_id"])
        if not s:
            continue
        drv, team = team_of(e["round_entry_id"])
        e["_driver"], e["_team"] = drv, team
        entry_session[e["id"]] = s
        entry_driver[e["id"]] = drv
        rid = s["round_id"]
        if s["type"] == "R":
            race_entries[rid].append(e)
        elif s["type"] == "SR":
            year = seasons[rounds[rid]["season_id"]]
            sprint_points[(drv, year)] += float(e["points"] or 0)
        elif s["type"] in QUALI_TYPES:
            quali_entries[rid].append((s["type"], e))

    # --- vueltas: mejores vueltas + vuelta a vuelta de carrera (1996+) -------
    best_race_lap = {}   # round_id -> (ms, driver_id)
    best_quali_lap = {}  # round_id -> (ms, driver_id)
    drv_quali = {}       # (round_id, driver_id) -> mejor vuelta de clasificación
    lap_rows = defaultdict(dict)  # session_entry_id -> {vuelta: (ms, pos)}
    lap_number = {}      # lap.id -> (session_entry_id, número) para boxes
    driver_fl = set()
    for lap in read(d, "lap"):
        if lap["is_deleted"] == "t":
            continue
        s = entry_session.get(lap["session_entry_id"])
        if not s:
            continue
        ms = to_ms(lap["time"])
        rid = s["round_id"]
        drv = entry_driver[lap["session_entry_id"]]
        if s["type"] == "R" and lap["number"]:
            n = int(lap["number"])
            lap_rows[lap["session_entry_id"]][n] = (ms, num(lap["position"]))
            lap_number[lap["id"]] = n
        if not ms or lap["is_entry_fastest_lap"] != "t":
            continue
        if s["type"] == "R":
            target = best_race_lap
        elif s["type"] in QUALI_TYPES:
            target = best_quali_lap
            k = (rid, drv)
            if k not in drv_quali or ms < drv_quali[k]:
                drv_quali[k] = ms
        else:
            continue
        if rid not in target or ms < target[rid][0]:
            target[rid] = (ms, drv)

    pit_laps = defaultdict(set)   # session_entry_id -> vueltas de entrada a boxes
    pit_dur = defaultdict(list)   # session_entry_id -> duraciones ms
    for p in read(d, "pitstop"):
        n = lap_number.get(p["lap_id"])
        if n:
            pit_laps[p["session_entry_id"]].add(n)
        ms = to_ms(p["duration"])
        if ms and ms < 120000:  # descarta banderas rojas
            pit_dur[p["session_entry_id"]].append(ms)

    def clean_laps(eid):
        """Vueltas representativas: sin vuelta 1, sin in/out lap, sin SC (>107% de la mediana)."""
        laps = lap_rows.get(eid, {})
        pits = pit_laps.get(eid, set())
        out = [ms for n, (ms, _) in laps.items()
               if ms and n > 1 and n not in pits and (n - 1) not in pits]
        if len(out) < 5:
            return []
        med = median(out)
        return [x for x in out if x <= med * 1.07]

    # Vuelta rápida según fastest_lap_rank (más completo que la tabla de vueltas)
    for rid, entries in race_entries.items():
        for e in entries:
            if e["fastest_lap_rank"] == "1":
                driver_fl.add((rid, e["_driver"]))

    # --- pole position --------------------------------------------------------
    def pole_of(rid):
        q = quali_entries.get(rid, [])
        for t in ("Q3", "QO", "QB", "QA", "Q2", "Q1"):
            for typ, e in q:
                if typ == t and e["position"] == "1":
                    return e["_driver"]
        for e in race_entries.get(rid, []):
            if e["grid"] == "1":
                return e["_driver"]
        return None

    # --- campeonatos: posición final por año -------------------------------
    final_round = {}
    for r in rounds.values():
        y = seasons[r["season_id"]]
        final_round[y] = max(final_round.get(y, 0), int(r["number"]))
    completed_years = set()
    for rid, r in rounds.items():
        y = seasons[r["season_id"]]
        if int(r["number"]) == final_round[y] and race_entries.get(rid):
            completed_years.add(y)

    champ = {}  # (driver_id, year) -> (round, session, pos, pts)
    for c in read(d, "driverchampionship"):
        if c["is_eligible"] == "f" and not c["position"]:
            continue
        key = (c["driver_id"], int(c["year"]))
        order = (int(c["round_number"] or 0), int(c["session_number"] or 0))
        if key not in champ or order > champ[key][0]:
            champ[key] = (order, num(c["position"]), float(c["points"] or 0))
    # Sólo nos quedamos con la última ronda del año (algunos pilotos dejan de figurar antes)
    last_order = defaultdict(tuple)
    for (drv, y), (order, _, _) in champ.items():
        last_order[y] = max(last_order[y], order)

    # --- recorrido por carrera ---------------------------------------------
    ordered_rounds = sorted(rounds.values(), key=lambda r: (r["date"], int(r["number"])))
    drv_races = defaultdict(list)
    circuit_races = defaultdict(list)
    team_names = {}  # team_id -> nombre
    race_index = []
    drv_events = defaultdict(list)  # fechas para debut, primera victoria, etc.
    # Vacía las carpetas sin borrarlas (si se borran, `astro dev` deja de servirlas)
    for sub in ("d", "c", "r"):
        folder = os.path.join(OUT, sub)
        os.makedirs(folder, exist_ok=True)
        for name in os.listdir(folder):
            if name.endswith(".json"):
                os.remove(os.path.join(folder, name))

    for r in ordered_rounds:
        rid = r["id"]
        entries = race_entries.get(rid)
        if not entries:
            continue
        year = seasons[r["season_id"]]
        circ = circuits[r["circuit_id"]]
        pole = pole_of(rid)

        started = [e for e in entries if e["status"] != STATUS_DNS]
        finishers = [e for e in started if e["is_classified"] == "t"]
        winner = next((e for e in entries if e["position"] == "1"), None)

        # Cambio de posiciones: suma de |grilla - final| de los clasificados con grilla > 0
        moves = [abs(int(e["grid"]) - int(e["position"])) for e in finishers
                 if num(e["grid"]) and num(e["position"])]

        # --- ritmo por piloto en esta carrera -----------------------------
        win_laps = num(winner["laps_completed"]) if winner else 0
        info = {}
        for e in entries:
            cl = clean_laps(e["id"])
            pace = median(cl) if cl and len(cl) >= max(5, (win_laps or 0) * 0.5) else None
            info[e["id"]] = {
                "pace": pace,
                "cons": round(pstdev(cl) / median(cl) * 100, 3) if pace else None,
                "q": drv_quali.get((rid, e["_driver"])),
            }
        paces = [i["pace"] for i in info.values() if i["pace"]]
        best_pace = min(paces) if paces else None
        bq = best_quali_lap.get(rid)
        by_team = defaultdict(list)
        for e in entries:
            by_team[e["_team"]].append(e)

        def pct(a, b):
            return round((a / b - 1) * 100, 3) if a and b else None

        race_file = []
        for e in entries:
            drv = e["_driver"]
            team_names[e["_team"]] = teams[e["_team"]]["name"]
            pos = num(e["position"])
            classified = e["is_classified"] == "t"
            dns = e["status"] == STATUS_DNS
            modern = MODERN_POINTS[pos - 1] if classified and pos and pos <= 10 else 0
            me = info[e["id"]]
            laps = lap_rows.get(e["id"], {})
            lap1 = laps.get(1, (None, None))[1]
            grid = num(e["grid"])
            durs = pit_dur.get(e["id"], [])
            mates = [m for m in by_team[e["_team"]] if m is not e]
            mate = mates[0] if len(mates) == 1 else None
            mi = info[mate["id"]] if mate else {}
            drv_events[drv].append((r["date"], r["name"], circ["reference"], year, int(r["number"]),
                                    pos if classified else None, 0 if dns else 1, 1 if pole == drv else 0))
            drv_races[drv].append([
                year,
                int(r["number"]),
                circ["reference"],
                e["_team"],
                grid,
                pos if classified else None,
                e["detail"] or "",
                float(e["points"] or 0),
                1 if (rid, drv) in driver_fl else 0,
                1 if pole == drv else 0,
                0 if dns else 1,
                modern,
                pct(me["pace"], best_pace),                       # 12 ritmo % vs mejor
                pct(me["q"], bq[0] if bq else None),              # 13 % vs pole
                me["cons"],                                       # 14 consistencia (CV %)
                grid - lap1 if grid and lap1 else None,           # 15 posiciones ganadas vuelta 1
                round(sum(durs) / len(durs)) if durs else None,   # 16 parada media ms
                len(pit_laps.get(e["id"], ())) or None,           # 17 paradas
                drivers[mate["_driver"]]["reference"] if mate else None,  # 18 compañero
                pct(me["q"], mi.get("q")),                        # 19 % clasif. vs compañero
                pct(me["pace"], mi.get("pace")),                  # 20 % ritmo vs compañero
            ])
            if laps:
                n_max = max(laps)
                race_file.append({
                    "r": drivers[drv]["reference"],
                    "nm": f"{drivers[drv]['forename']} {drivers[drv]['surname']}",
                    "c": drivers[drv]["abbreviation"],
                    "t": teams[e["_team"]]["name"],
                    "g": grid,
                    "f": pos if classified else None,
                    "d": e["detail"] or "",
                    "p": [laps.get(n, (None, None))[1] for n in range(1, n_max + 1)],
                    "ms": [laps.get(n, (None, None))[0] for n in range(1, n_max + 1)],
                    "pit": sorted(pit_laps.get(e["id"], ())),
                    "pace": me["pace"],
                })
        race_index.append([year, int(r["number"]), r["name"], circ["reference"], 1 if race_file else 0])
        if race_file:
            race_file.sort(key=lambda x: (x["f"] is None, x["f"] or 99))
            with open(os.path.join(OUT, "r", f"{year}-{int(r['number'])}.json"), "w", encoding="utf-8") as f:
                json.dump({"y": year, "rd": int(r["number"]), "n": r["name"], "c": circ["reference"],
                           "cn": circ["name"], "dt": r["date"], "drivers": race_file},
                          f, ensure_ascii=False, separators=(",", ":"))

        brl = best_race_lap.get(rid)
        bql = best_quali_lap.get(rid)
        circuit_races[circ["reference"]].append({
            "y": year,
            "rd": int(r["number"]),
            "n": r["name"],
            "dt": r["date"],
            "w": drivers[winner["_driver"]]["reference"] if winner else None,
            "wt": teams[winner["_team"]]["name"] if winner else None,
            "wg": num(winner["grid"]) if winner else None,
            "p": drivers[pole]["reference"] if pole else None,
            "pt": bql[0] if bql else None,
            "fl": brl[0] if brl else None,
            "fld": drivers[brl[1]]["reference"] if brl else None,
            "rt": to_ms(winner["time"]) if winner else None,
            "laps": num(winner["laps_completed"]) if winner else None,
            "st": len(started),
            "fin": len(finishers),
            "mv": round(sum(moves) / len(moves), 2) if moves else None,
        })

    # --- archivos por piloto ---------------------------------------------
    meta_drivers = []
    for drv_id, races in drv_races.items():
        dr = drivers[drv_id]
        ref = dr["reference"]
        by_year = defaultdict(list)
        for row in races:
            by_year[row[0]].append(row)
        seasons_out = []
        titles = 0
        for y in sorted(by_year):
            rows = by_year[y]
            c = champ.get((drv_id, y))
            pos = c[1] if c and c[0] == last_order[y] else None
            if pos == 1 and y in completed_years:
                titles += 1
            team_count = defaultdict(int)
            for row in rows:
                team_count[row[3]] += 1
            seasons_out.append({
                "y": y,
                "t": sorted(team_count, key=lambda t: -team_count[t]),
                "cp": pos,
                "pts": c[2] if c and c[0] == last_order[y] else sum(r[7] for r in rows) + sprint_points[(drv_id, y)],
                "done": y in completed_years,
            })
        starts = sum(r[10] for r in races)
        wins = sum(1 for r in races if r[5] == 1)
        podiums = sum(1 for r in races if r[5] and r[5] <= 3)
        poles = sum(r[9] for r in races)
        years = sorted(by_year)
        name = f"{dr['forename']} {dr['surname']}"
        meta_drivers.append([
            ref, name, dr["abbreviation"], dr["country_code"], years[0], years[-1],
            starts, wins, podiums, poles, titles, round(sum(s["pts"] for s in seasons_out), 1),
        ])
        used_teams = {r[3] for r in races}
        out = {
            "ref": ref,
            "name": name,
            "code": dr["abbreviation"],
            "nat": dr["nationality"],
            "cc": dr["country_code"],
            "dob": dr["date_of_birth"],
            "num": dr["permanent_car_number"],
            "wiki": dr["wikipedia"],
            "teams": {t: team_names[t] for t in used_teams},
            "seasons": seasons_out,
            # [año, ronda, circuito, equipo, grilla, pos, detalle, pts, vr, pole, largó, pts2010,
            #  ritmo%, clasif%, consistencia, vuelta1, paradaMedia, paradas, compañero, tmQ%, tmRitmo%]
            "races": races,
            "firsts": firsts(drv_events[drv_id], dr["date_of_birth"]),
        }
        with open(os.path.join(OUT, "d", f"{ref}.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))

    # --- archivos por circuito -------------------------------------------
    meta_circuits = []
    by_ref = {c["reference"]: c for c in circuits.values()}
    for ref, races in circuit_races.items():
        c = by_ref[ref]
        meta_circuits.append([
            ref, c["name"], c["locality"], c["country"], c["country_code"],
            num(c["latitude"], float), num(c["longitude"], float),
            len(races), races[0]["y"], races[-1]["y"],
        ])
        out = {
            "ref": ref, "name": c["name"], "loc": c["locality"], "country": c["country"],
            "cc": c["country_code"], "lat": num(c["latitude"], float), "lon": num(c["longitude"], float),
            "alt": num(c["altitude"], float), "wiki": c["wikipedia"], "races": races,
        }
        with open(os.path.join(OUT, "c", f"{ref}.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))

    meta_drivers.sort(key=lambda m: (-m[10], -m[7], -m[6]))
    meta_circuits.sort(key=lambda m: -m[7])
    meta = {
        "built": date.today().isoformat(),
        "source": "Jolpica F1 (api.jolpi.ca)",
        "seasons": sorted(set(seasons.values()) & {r[0] for v in drv_races.values() for r in v}),
        "completed": sorted(completed_years),
        # [ref, nombre, código, país, desde, hasta, largadas, victorias, podios, poles, títulos, puntos]
        "drivers": meta_drivers,
        # [ref, nombre, localidad, país, cc, lat, lon, carreras, desde, hasta]
        "circuits": meta_circuits,
        # [año, ronda, nombre, circuito, tieneVueltas]
        "races": race_index,
    }
    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    log(f"OK: {len(meta_drivers)} pilotos, {len(meta_circuits)} circuitos -> {OUT}")
    # Conserva fotos y resúmenes de Wikipedia (scripts/build_media.py) al regenerar
    if os.path.exists(os.path.join(ROOT, "data", "media.json")):
        import subprocess
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_media.py"), "--apply"], check=False)


if __name__ == "__main__":
    main()
