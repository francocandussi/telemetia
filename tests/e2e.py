#!/usr/bin/env python3
"""
Prueba de punta a punta de Telemetria: maneja Firefox por WebDriver (sin dependencias de Python).

Requisitos: Firefox + geckodriver, y el sitio servido.
    npm run build && npm run preview          # en una terminal
    geckodriver --port 4444                    # en otra
    python3 tests/e2e.py [carpeta_capturas]    # o: npm run test:e2e

Variables: SITE_URL (http://localhost:4321; para la web publicada:
https://francocandussi.github.io/telemetria), WEBDRIVER_URL (http://localhost:4444).
Sale con código 1 si alguna prueba falla.
"""
import base64, json, os, sys, tempfile, time, urllib.error, urllib.request

W = os.environ.get("WEBDRIVER_URL", "http://localhost:4444")
SITE = os.environ.get("SITE_URL", "http://localhost:4321").rstrip("/")
EL = "element-6066-11e4-a52e-4f735466cecf"
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="telemetria-e2e-")
os.makedirs(OUT, exist_ok=True)
results = []


def req(method, path, body=None):
    r = urllib.request.Request(W + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(r, timeout=120))["value"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(json.load(e).get("value", {}).get("message", str(e)))


caps = {"capabilities": {"alwaysMatch": {"moz:firefoxOptions": {
    "args": ["-headless"],
    "prefs": {"devtools.console.stdout.content": True}}}}}
S = req("POST", "/session", caps)["sessionId"]
req("POST", f"/session/{S}/window/rect", {"width": 1400, "height": 1000})
s = f"/session/{S}"


def go(path, wait=2.5):
    req("POST", f"{s}/url", {"url": SITE + path})
    time.sleep(wait)


def js(code, *args):
    return req("POST", f"{s}/execute/sync", {"script": code, "args": list(args)})


def find(css):
    return req("POST", f"{s}/element", {"using": "css selector", "value": css})[EL]


def click(css):
    try:
        req("POST", f"{s}/element/{find(css)}/click", {})
    except RuntimeError as e:
        if not any(m in str(e) for m in ("scrolled into view", "not interactable", "obscures")):
            raise
        js("document.querySelector(arguments[0]).click()", css)
    time.sleep(0.6)


def typ(css, text):
    req("POST", f"{s}/element/{find(css)}/value", {"text": text})
    time.sleep(0.5)


def count(css):
    return js("return document.querySelectorAll(arguments[0]).length", css)


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("  OK  " if cond else "  FALLA ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def shot(name):
    open(f"{OUT}/{name}.png", "wb").write(base64.b64decode(req("GET", f"{s}/moz/screenshot/full")))


def hover(css, dx=0):
    js("document.querySelector(arguments[0]).scrollIntoView({block:'center'})", css)
    time.sleep(0.3)
    eid = find(css)
    req("POST", f"{s}/actions", {"actions": [{"type": "pointer", "id": "m", "parameters": {"pointerType": "mouse"},
                                              "actions": [{"type": "pointerMove", "origin": {EL: eid}, "x": dx, "y": 0, "duration": 50}]}]})
    time.sleep(0.4)


try:
    print("Inicio")
    go("/")
    check("título y 4 secciones", count(".sec") == 4)
    check("ranking de victorias con 10 pilotos", count(".board li") == 20)
    click(".cta .btn.primary")
    check("botón 'Comparar pilotos' navega", js("return location.pathname").endswith("/pilotos/"))

    print("Pilotos")
    time.sleep(2)
    check("arranca con 3 pilotos", count(".chip") == 3, count(".chip"))
    typ("input[type=search]", "fangio")
    check("el buscador sugiere a Fangio", "Fangio" in js("return document.querySelector('[role=listbox]')?.innerText || ''"))
    typ("input[type=search]", "")  # Enter
    time.sleep(1.5)
    check("Enter agrega a Fangio (4 pilotos)", count(".chip") == 4)
    check("con 4 el buscador se bloquea", js("return document.querySelector('input[type=search]').disabled") is True)
    check("la URL guarda la selección", "fangio" in js("return location.search"))
    check("tabla comparativa con 4 columnas de pilotos", count("table.cmp thead th") == 5)
    check("mano a mano sólo entre quienes corrieron juntos (HAM-MSC, MSC-SEN)", count(".h2h") == 2, count(".h2h"))
    click(".chip button")
    check("quitar un piloto (quedan 3)", count(".chip") == 3)
    js("[...document.querySelectorAll('.pill')].find(b => b.textContent.includes('Senna vs Prost')).click()")
    time.sleep(1.5)
    check("atajo Senna vs Prost", count(".chip") == 2 and "senna,prost" in js("return location.search"))
    senna_wins = js("return [...document.querySelectorAll('table.cmp tr')].find(r => r.cells[0]?.textContent==='Victorias')?.cells[1]?.textContent")
    check("Senna: 41 victorias", senna_wins == "41", senna_wins)
    js("const s=document.querySelectorAll('.range select')[0]; s.value=[...s.options].find(o=>o.text==='1988').value; s.dispatchEvent(new Event('change', {bubbles: true}))")
    time.sleep(1)
    w88 = js("return [...document.querySelectorAll('table.cmp tr')].find(r => r.cells[0]?.textContent==='Victorias')?.cells[1]?.textContent")
    check("filtro desde 1988 recalcula (Senna 35 victorias)", w88 == "35", w88)
    click(".seg button:nth-child(2)")
    check("eje 'Edad' en victorias acumuladas", js("return document.querySelector('.seg button:nth-child(2)').getAttribute('aria-pressed')") == "true")
    hover(".chart svg", 40)
    check("tooltip al pasar el mouse por un gráfico", count(".tip") >= 1)
    click(".tbtn")
    check("'Ver tabla' muestra los datos del gráfico", count(".tbl table tbody tr") > 5)

    print("Fotos y datos nuevos")
    go("/piloto/hamilton/", 3)
    check("foto de Hamilton enlazada desde Wikimedia", "wikimedia.org" in (js("return document.querySelector('.hero img')?.src || ''")))
    check("crédito y licencia de la foto", "CC" in js("return document.querySelector('.hero figcaption')?.innerText || ''") or "OGL" in js("return document.querySelector('.hero figcaption')?.innerText || ''"))
    check("resumen en español de Wikipedia", "piloto" in js("return document.querySelector('.bio')?.innerText || ''"))
    check("hitos: debut a los 22 años", "22 años" in js("return document.querySelector('.timeline')?.innerText || ''"))
    check("circuitos favoritos, en casa, lluvia y velocidad", count(".extra .card") >= 4, count(".extra .card"))
    check("las fotos cargan de verdad", js("const i=document.querySelector('.hero img'); return !!i && i.complete && i.naturalWidth > 0") is True)
    go("/piloto/hawthorn/", 2)
    check("piloto sin foto libre muestra iniciales", js("return document.querySelector('.hero .ini')?.innerText") == "MH")
    go("/circuito/monaco/", 3)
    check("mapa del circuito", "wikimedia.org" in js("return document.querySelector('.hero img')?.src || ''"))
    check("ficha técnica: 19 curvas", "19" in js("return [...document.querySelectorAll('.tech .kpi')].find(k=>k.innerText.toLowerCase().includes('curvas'))?.innerText || ''"))
    check("probabilidades de SC/VSC/roja/lluvia", count(".pcard") == 4)
    check("tabla año por año", count(".yrs tbody tr") >= 6)
    check("gráficos de velocidad y temperatura", count(".chart svg path.line") >= 4)
    go("/circuito/jeddah/", 2)
    check("Jeddah muestra el trazado, no el logo", "Logo" not in js("return document.querySelector('.hero img')?.src || ''"))

    print("Ficha de piloto")
    go("/piloto/fangio/")
    check("ficha de Fangio", "Fangio" in js("return document.querySelector('h1').innerText"))
    check("nacionalidad en español", "ARGENTINA" in js("return document.querySelector('.eyebrow').innerText").upper())
    check("5 títulos", js("return document.querySelector('.kpi b').innerText") == "5")

    print("Circuitos")
    go("/circuitos/")
    check("arranca con 3 circuitos", count(".ccard") == 3)
    n1 = count(".tall tbody tr")
    click("[role=tab]:nth-child(2)")
    n2 = count(".tall tbody tr")
    check("pestañas de ediciones cambian la tabla (Monza 76 → Mónaco 72)", n1 == 76 and n2 == 72, f"{n1} → {n2}")
    check("comparativa con datos de la era moderna", "Probabilidad de Safety Car" in js("return document.querySelector('table')?.innerText || ''"))
    check("mapas en las tarjetas", count(".ccard img") == 3)
    js("[...document.querySelectorAll('.seg button')].find(b=>b.textContent.includes('récord')).click()")
    time.sleep(0.6)
    check("modo '% sobre el récord'", "%" in js("return document.querySelector('.grid .chart svg .grid text')?.textContent || ''"))

    print("Vuelta a vuelta")
    go("/carrera/?y=2008&r=18", 3)
    check("carga Brasil 2008 (Interlagos)", "Carlos Pace" in js("return document.querySelector('.controls .meta')?.innerText || ''"))
    check("ganó Massa", "Massa" in js("return document.querySelector('.rt tbody tr')?.innerText || ''"))
    check("tabla con toda la grilla", count(".rt tbody tr") >= 18, count(".rt tbody tr"))
    before = count(".rt tr.on")
    click(".rt tbody tr:nth-child(6)")
    check("tocar una fila suma un piloto", count(".rt tr.on") == before + 1)
    check("gráfico de posiciones con todos los autos", count(".chart svg path.line") >= 20)
    go("/carrera/?y=1800&r=99", 3)
    check("URL inválida cae en la última carrera sin romperse", count(".rt tbody tr") > 10)

    print("Telemetría")
    go("/telemetria/", 3)
    check("arranca con 2 vueltas", count(".chips li .dot") == 2, count(".chips li .dot"))
    js("const s=document.querySelector('.controls select'); s.value='2018'; s.dispatchEvent(new Event('change', {bubbles: true}))")
    time.sleep(2.5)
    check("cambia a 2018", "2018" in js("return [...document.querySelectorAll('.section-title')].pop()?.innerText || ''"))
    click(".pick tbody tr:nth-child(1)")
    time.sleep(1)
    check("suma una vuelta de otro año (3 vueltas)", count(".chips li .dot") == 3)
    check("6 canales de gráficos", count(".tel-grid .chart") >= 5)
    hover(".tel-grid .chart svg", 100)
    check("cursor sincronizado en todos los gráficos", count(".tip") >= 4, count(".tip"))
    shot("tel_crossyear")
    click(".seg button:nth-child(2)")
    time.sleep(2.5)
    check("modo carrera: estrategia de neumáticos", count(".srow:not(.axis)") >= 18, count(".srow:not(.axis)"))
    check("franja de condiciones (clima, SC)", "Safety Car" in js("return document.querySelector('.env')?.innerText || ''"))
    click(".srow:nth-child(5) .sname")
    check("tocar un piloto lo suma al ritmo", count(".srow.on") == 4)
    go("/telemetria/?y=2022&r=20&l=2022-20-PER", 3)
    check("piloto sin telemetría no rompe la página", count(".pick tbody tr") >= 18)
    noTel = js("return [...document.querySelectorAll('.pick tbody tr')].find(r=>r.innerText.includes('Pérez'))?.innerText || ''")
    check("Pérez 2022 México figura 'sin telemetría'", "sin telemetría" in noTel)

    print("Tema y móvil")
    go("/")
    t0 = js("return document.documentElement.dataset.theme || ''")
    click(".theme")
    t1 = js("return document.documentElement.dataset.theme")
    go("/pilotos/")
    t2 = js("return document.documentElement.dataset.theme")
    check("cambiar tema y que persista", t1 != t0 and t1 == t2, f"{t0}->{t1}->{t2}")
    req("POST", f"{s}/window/rect", {"width": 390, "height": 844})
    for path in ["/", "/pilotos/", "/circuitos/", "/carrera/", "/telemetria/", "/piloto/hamilton/"]:
        go(path, 2.5)
        ov = js("return document.documentElement.scrollWidth - window.innerWidth")
        check(f"móvil sin desborde horizontal: {path}", ov <= 1, f"{ov}px")
    go("/pilotos/", 2.5)
    shot("mobile_pilotos")
    go("/telemetria/", 3)
    shot("mobile_tel")
finally:
    req("DELETE", s)

ok = sum(1 for r in results if r[1])
print(f"\n{ok}/{len(results)} pruebas OK · capturas en {OUT}")
sys.exit(0 if ok == len(results) else 1)
