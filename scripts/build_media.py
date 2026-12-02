#!/usr/bin/env python3
"""
Fotos, créditos y resúmenes en español de Wikipedia para cada piloto y circuito.

No descarga imágenes: guarda el link a la miniatura de Wikimedia Commons (la web la
carga directo desde ahí), con autor y licencia para mostrar la atribución que exigen
las licencias CC. Sólo usa imágenes alojadas en Commons (libres); las que están sólo
en la Wikipedia en inglés suelen ser "fair use" y se descartan.

    python3 scripts/build_media.py        # genera data/media.json y lo aplica a public/data
    python3 scripts/build_media.py --apply  # sólo vuelve a aplicar data/media.json (sin red)

Requiere haber corrido scripts/build_data.py.
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "public", "data")
MEDIA = os.path.join(ROOT, "data", "media.json")
UA = {"User-Agent": "telemetria-build/1.0 (proyecto educativo sin fines de lucro)"}
SIZE = {"d": 320, "c": 640}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def api(host, params, tries=8):
    params = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    url = f"https://{host}/w/api.php?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                data = json.load(r)
            if "error" in data and data["error"].get("code") == "maxlag":
                raise RuntimeError("maxlag")
            time.sleep(1.0)  # 1 pedido por segundo: Wikimedia limita a clientes anónimos
            return data
        except urllib.error.HTTPError as e:
            if i == tries - 1:
                raise
            wait = int(e.headers.get("Retry-After") or 0) or 10 * (i + 1)
            log(f"  {host}: HTTP {e.code}, espero {wait}s")
            time.sleep(wait)
        except Exception as e:  # noqa: BLE001 - reintentos de red
            if i == tries - 1:
                raise
            log(f"  reintento ({e})")
            time.sleep(3 * (i + 1))


def chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def title_of(url):
    if not url or "wikipedia.org/wiki/" not in url:
        return None
    return urllib.parse.unquote(url.split("/wiki/", 1)[1]).replace("_", " ").split("#")[0]


def strip_html(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def collect(kind, items):
    """items: {ref: titulo_en} -> {ref: {img, es}}"""
    out = {}
    # 1) Wikipedia en inglés: imagen principal + enlace a la versión en español
    by_title = {}
    for batch in chunks(sorted(set(items.values())), 50):
        cont = {}
        while True:
            d = api("en.wikipedia.org", {
                "action": "query", "titles": "|".join(batch), "redirects": "1",
                "prop": "pageimages|langlinks", "piprop": "thumbnail|name", "pithumbsize": str(SIZE[kind]),
                "pilimit": "50", "lllang": "es", "lllimit": "max", **cont,
            })
            q = d.get("query", {})
            alias = {}
            for k in ("normalized", "redirects"):
                for n in q.get(k, []):
                    alias[n["to"]] = alias.get(n["from"], n["from"])
            for p in q.get("pages", []):
                orig = p["title"]
                while orig in alias:
                    orig = alias[orig]
                e = by_title.setdefault(orig, {})
                if p.get("pageimage"):
                    e["file"] = p["pageimage"]
                if p.get("thumbnail"):
                    e["thumb"] = p["thumbnail"]
                for ll in p.get("langlinks", []):
                    e["es"] = ll.get("title")
                # también bajo el título final, por si la clave original difiere
                by_title.setdefault(p["title"], e)
            if "continue" not in d:
                break
            cont = d["continue"]
    # 2) Commons: licencia y autor (si el archivo no está en Commons, no es libre)
    files = sorted({e["file"] for e in by_title.values() if e.get("file")})
    meta = {}
    for batch in chunks(files, 50):
        d = api("commons.wikimedia.org", {
            "action": "query", "titles": "|".join("File:" + f for f in batch),
            "prop": "imageinfo", "iiprop": "extmetadata|url", "iiextmetadatafilter": "LicenseShortName|Artist|LicenseUrl",
        })
        for p in d.get("query", {}).get("pages", []):
            if p.get("missing") or not p.get("imageinfo"):
                continue
            ii = p["imageinfo"][0]
            m = ii.get("extmetadata", {})
            meta[p["title"].removeprefix("File:").replace(" ", "_")] = {
                "license": strip_html(m.get("LicenseShortName", {}).get("value")),
                "licenseUrl": m.get("LicenseUrl", {}).get("value"),
                "author": strip_html(m.get("Artist", {}).get("value"))[:120],
                "page": ii.get("descriptionurl"),
            }
    # 3) Resúmenes en español
    es_titles = sorted({e["es"] for e in by_title.values() if e.get("es")})
    extracts = {}
    for batch in chunks(es_titles, 20):
        cont = {}
        while True:
            d = api("es.wikipedia.org", {
                "action": "query", "titles": "|".join(batch), "redirects": "1", "prop": "extracts",
                "exintro": "1", "explaintext": "1", "exsentences": "3", "exlimit": "20", **cont,
            })
            q = d.get("query", {})
            alias = {}
            for k in ("normalized", "redirects"):
                for n in q.get(k, []):
                    alias[n["to"]] = alias.get(n["from"], n["from"])
            for p in q.get("pages", []):
                orig = p["title"]
                while orig in alias:
                    orig = alias[orig]
                if p.get("extract"):
                    txt = re.sub(r"\s*\([^)]*\)", "", p["extract"], count=1)  # quita (fechas, pronunciación)
                    extracts[orig] = extracts[p["title"]] = re.sub(r"\s+", " ", txt).strip()
            if "continue" not in d:
                break
            cont = d["continue"]

    for ref, title in items.items():
        e = by_title.get(title, {})
        rec = {}
        f = (e.get("file") or "").replace(" ", "_")
        if f and e.get("thumb") and f in meta and meta[f]["license"]:
            rec["img"] = {"src": e["thumb"]["source"], "w": e["thumb"]["width"], "h": e["thumb"]["height"], **meta[f]}
        if e.get("es"):
            rec["es"] = {
                "title": e["es"],
                "url": "https://es.wikipedia.org/wiki/" + urllib.parse.quote(e["es"].replace(" ", "_")),
                "text": extracts.get(e["es"]),
            }
        out[ref] = rec
    return out


MAP_HINT = re.compile(r"(track|layout|map|circuit|course|plan)", re.I)
NOT_MAP = re.compile(r"(logo|flag|location|locator|aerial|icon|wordmark)", re.I)


def map_instead_of_logo(title, last_year=None, width=640):
    """Si la imagen principal de un circuito es su logo, busca en el artículo un mapa del trazado."""
    d = api("en.wikipedia.org", {"action": "query", "titles": title, "redirects": "1", "prop": "images", "imlimit": "max"})
    files = [i["title"].removeprefix("File:") for p in d.get("query", {}).get("pages", []) for i in p.get("images", [])]
    svgs = [f for f in files if f.lower().endswith(".svg") and not NOT_MAP.search(f)]
    cands = [f for f in svgs if MAP_HINT.search(f)]
    if not cands:
        # Mapas nombrados por época ("Brands Hatch 1976-1987.svg"): el que cubra la última F1 ahí
        name = title.split(" (")[0].lower()
        by_era = []
        for f in svgs:
            if not f.lower().startswith(name):
                continue
            ys = [int(y) for y in re.findall(r"(?:19|20)\d\d", f)]
            if ys and last_year:
                lo, hi = min(ys), max(ys) if len(ys) > 1 else 9999
                by_era.append((0 if lo <= last_year <= hi else abs(last_year - lo), f))
        cands = [f for _, f in sorted(by_era)]
    for f in cands:
        q = api("commons.wikimedia.org", {
            "action": "query", "titles": "File:" + f, "prop": "imageinfo", "iiprop": "extmetadata|url",
            "iiurlwidth": str(width), "iiextmetadatafilter": "LicenseShortName|Artist|LicenseUrl",
        })
        page = q.get("query", {}).get("pages", [{}])[0]
        if page.get("missing") or not page.get("imageinfo"):
            continue
        ii = page["imageinfo"][0]
        m = ii.get("extmetadata", {})
        lic = strip_html(m.get("LicenseShortName", {}).get("value"))
        if not lic:
            continue
        return {"src": ii["thumburl"], "w": ii["thumbwidth"], "h": ii["thumbheight"], "license": lic,
                "licenseUrl": m.get("LicenseUrl", {}).get("value"),
                "author": strip_html(m.get("Artist", {}).get("value"))[:120], "page": ii.get("descriptionurl")}
    return None


def fix_logos(media):
    meta = json.load(open(os.path.join(DATA, "meta.json"), encoding="utf-8"))
    n = 0
    for c in meta["circuits"]:
        rec = media["c"].get(c[0]) or {}
        img = rec.get("img") or {}
        if img and "logo" not in (img.get("page") or "").lower():
            continue
        title = title_of(json.load(open(os.path.join(DATA, "c", f"{c[0]}.json"), encoding="utf-8")).get("wiki"))
        alt = map_instead_of_logo(title, c[9]) if title else None
        if alt:
            rec["img"] = alt
            media["c"][c[0]] = rec
            n += 1
            log(f"  {c[0]}: logo reemplazado por {alt['page'].rsplit('/', 1)[-1]}")
    return n


def apply(media):
    """Escribe img/es dentro de public/data/d|c/<ref>.json."""
    n = 0
    for kind in ("d", "c"):
        for ref, rec in media.get(kind, {}).items():
            path = os.path.join(DATA, kind, f"{ref}.json")
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            d["img"] = rec.get("img")
            d["es"] = rec.get("es")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="sólo aplica data/media.json existente")
    ap.add_argument("--fix-logos", action="store_true", help="reemplaza logos de circuitos por el mapa del trazado")
    args = ap.parse_args()
    if args.apply or args.fix_logos:
        with open(MEDIA, encoding="utf-8") as f:
            media = json.load(f)
        if args.fix_logos:
            fix_logos(media)
            with open(MEDIA, "w", encoding="utf-8") as f:
                json.dump(media, f, ensure_ascii=False, indent=0, separators=(",", ":"))
    else:
        meta = json.load(open(os.path.join(DATA, "meta.json"), encoding="utf-8"))
        drivers, circuits = {}, {}
        for d in meta["drivers"]:
            t = title_of(json.load(open(os.path.join(DATA, "d", f"{d[0]}.json"), encoding="utf-8")).get("wiki"))
            if t:
                drivers[d[0]] = t
        for c in meta["circuits"]:
            t = title_of(json.load(open(os.path.join(DATA, "c", f"{c[0]}.json"), encoding="utf-8")).get("wiki"))
            if t:
                circuits[c[0]] = t
        log(f"Consultando Wikipedia: {len(drivers)} pilotos, {len(circuits)} circuitos…")
        media = {"source": "Wikipedia / Wikimedia Commons", "d": collect("d", drivers), "c": collect("c", circuits)}
        fix_logos(media)
        os.makedirs(os.path.dirname(MEDIA), exist_ok=True)
        with open(MEDIA, "w", encoding="utf-8") as f:
            json.dump(media, f, ensure_ascii=False, indent=0, separators=(",", ":"))
    n = apply(media)
    for kind, name in (("d", "pilotos"), ("c", "circuitos")):
        recs = media[kind].values()
        log(f"{name}: {sum(1 for r in recs if r.get('img'))}/{len(recs)} con foto libre · "
            f"{sum(1 for r in recs if (r.get('es') or {}).get('text'))} con resumen en español")
    log(f"OK: aplicado a {n} archivos")


if __name__ == "__main__":
    main()
