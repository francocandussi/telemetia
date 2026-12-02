# Telemetria — contexto del proyecto

Web estática para **comparar históricamente pilotos y circuitos de F1** (1950→hoy): estadísticas, ritmo de carrera y telemetría. Debe **cargar rápido y verse bien**.

- Web: https://francocandussi.github.io/telemetria/ · Repo (público): https://github.com/francocandussi/telemetria
- Carpeta local: `~/Desarrollo/proyectos/telemetIA` (la carpeta conserva el nombre viejo; el proyecto se llama **Telemetria**, sin tilde, en un solo color)

## Preferencias del usuario (respetar siempre)

- **Hablar siempre en español** (rioplatense: "compará", "elegí").
- **Preguntar antes de descargar o instalar** cualquier dependencia, paquete o archivo grande. Ojo con lo que instala solo: `astro check` pide `@astrojs/check` → usar `npx --no-install`.
- Dar **recomendación** con opciones; no listas eternas.
- Commit/push **sólo cuando lo pide**. Atribución: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Verificar de verdad (build + pruebas + capturas) antes de decir "listo".

## Stack y decisiones

- **Astro 7 + Svelte 5 (runes)**, sitio 100 % estático. Node 22 vía **nvm** (`export NVM_DIR="$HOME/.nvm"; . "$NVM_DIR/nvm.sh"` antes de npm/npx).
- **Gráficos SVG propios** (`src/components/LineChart.svelte`), sin librerías de gráficos. Reglas dataviz: colores categóricos fijos `--s1..--s4` (validados, color sigue a la entidad, no al orden), máx. 4 series, leyenda + etiquetas directas, tooltip con crosshair, "Ver tabla", modo oscuro por defecto + claro.
- Datos precalculados en **JSON estáticos** (`public/data`), carga perezosa por piloto/circuito/carrera. Nada de APIs en el navegador.
- Python sólo con **biblioteca estándar** (scripts y pruebas). No hay venv.
- `base`: `/` en local; el workflow compila con `BASE_PATH=/telemetria` para GitHub Pages. Todo enlace/fetch pasa por `href()` / `getJSON()` de `src/lib/data.ts`.
- `npm run dev` en Astro 7 queda como daemon: `npx astro dev status|logs|stop`. Puerto 4321.

## Estructura

```
scripts/build_data.py       Jolpica (volcado CSV) -> public/data/{meta.json, d/<piloto>, c/<circuito>, r/<año>-<ronda>}
scripts/build_telemetry.py  TracingInsights -> public/data/t/{index.json, <año>-<ronda>-Q|R.json} + agregados public/data/x/{circuits,env,drivers}.json
scripts/build_media.py      Wikipedia -> data/media.json (fotos enlazadas + créditos + resumen en español), se aplica a d/ y c/
src/lib/data.ts             tipos, índices de filas (R.*), carga JSON, href(), parámetros URL
src/lib/stats.ts            careerStats, seasonSeries, cumulativeWins, headToHead, circuitStats
src/lib/format.ts           formatos es-AR, banderas, país en español (Intl.DisplayNames)
src/components/             LineChart, Picker, DriverCompare, CircuitCompare, RaceViewer, TelemetryViewer
src/pages/                  index, pilotos, circuitos, carrera, telemetria, piloto/[ref], circuito/[ref] (903 páginas)
tests/check_data.py         valida datos + enlaces (+ valores conocidos: Senna 41 vict., Fangio 5 títulos…)
tests/e2e.py                61 pruebas de uso en Firefox vía geckodriver (/snap/bin/geckodriver)
.github/workflows/deploy.yml  push a main -> build + check_data -> GitHub Pages
```

## Fuentes de datos

- **Jolpica F1** (sucesor de Ergast): volcado CSV `api.jolpi.ca/data/dumps/download/delayed/?dump_type=csv`. Vueltas desde 1996, boxes desde 2011, vuelta rápida desde 2004.
- **TracingInsights-Archive** (Apache-2.0, generado con FastF1), un repo por año 2018–2026. **Nunca clonar** (16–20 GB/año): el script baja sólo `laptimes.json` de cada piloto + `N_tel.json` de su mejor vuelta de clasificación + `laptimes.json` de carrera (~3 MB/GP). Remuestrea cada 10 m. Saltea lo existente; `--force`, `--gp`, `--no-race`, `--relink`.
- **Clima y control de carrera** (2018+): `weather.json` y `rcm.json` de cada sesión (`--env`). SC/VSC/roja salen de los mensajes de control.
- **Fotos**: Wikipedia/Wikimedia Commons, **enlazadas (hotlink), no descargadas** (decisión del usuario). Sólo archivos de Commons (libres); se muestra autor + licencia. Wikimedia limita a clientes anónimos (429): el script va a 1 pedido/s y respeta `Retry-After`. Pilotos sin foto → iniciales.
- **Descartado**: FastF1 directo (desde 3.9 exige suscripción paga F1 TV Access); OpenF1 (gratis pero sólo 2023+, ya no hace falta).

## Métricas (definiciones acordadas)

- Vueltas limpias: sin vuelta 1, sin in/out-lap, sin >107 % de la mediana (safety car).
- Ritmo = mediana de vueltas limpias en % sobre el mejor ritmo del GP. Distancia al compañero en clasif. y ritmo. Puntos normalizados con sistema 2010+.
- Métricas de ritmo sólo con ≥5 carreras con datos. Títulos sólo de temporadas terminadas.

## Correcciones ya hechas (no repetir errores)

- Telemetría del origen a veces cortada, vacía o con **distancia en cero** → se reconstruye integrando velocidad; se valida tiempo (±1 s) y largo (±4 % de la mediana); si falla se usa otra vuelta (`tl`) o queda `tel: null` ("sin telemetría", 9 casos reales).
- Vuelta "fantasma" sin sectores (Sainz Arabia 2022, 1:13,67) → una vuelta sin sectores completos sólo vale si la telemetría la confirma.
- **No usar** "descartar vueltas X % más rápidas que la mediana": rompe sesiones mixtas lluvia/seco (Países Bajos 2023, pole real 1:10,567).
- Códigos de piloto: mapear con todos los inscriptos de la temporada (no sólo los que terminaron).
- **Lluvia = % de vueltas con neumáticos INTERMEDIATE/WET** (≥10 % = carrera con lluvia). El sensor `wR` de la pista NO es confiable (marca lluvia en Mónaco 2019 y Monza 2018, que fueron secas).
- Compuestos "UNKNOWN"/"TEST_UNKNOWN" se filtran.
- Circuitos cuya imagen principal es un logo (Jeddah, Brands Hatch) → `--fix-logos` busca el mapa del trazado en el artículo.
- `build_data.py` vacía d/c/r sin borrar las carpetas (si se borran, `astro dev` deja de servirlas hasta reiniciarlo).
- 0 paradas promedio en carrera = faltan stints → se guarda como dato faltante.
- Desborde horizontal en móvil por el halo del hero → `main { overflow-x: clip }`.
- En pruebas, `new Event('change')` debe llevar `{bubbles: true}` (Svelte 5 delega eventos).

## Comandos

```bash
npm run data && npm run telemetry   # actualizar datos (telemetry baja sólo GPs nuevos + clima/SC)
npm run media                       # fotos/resúmenes de Wikipedia (lento: 1 pedido/s); --fix-logos, --apply
npm test                            # build + tests/check_data.py
npm run test:e2e                    # requiere sitio servido + geckodriver --port 4444
SITE_URL=https://francocandussi.github.io/telemetria npm run test:e2e   # contra la web publicada
```

## Limitaciones conocidas / ideas pendientes

- 2026: TracingInsights sólo tiene 4 GPs (dejó de actualizarse en mayo 2026).
- La sección "Telemetría" y la marca "Telemetria" se parecen (pestaña: "Telemetría · Telemetria"); se ofreció renombrar la sección, sin respuesta.
- Ideas ofrecidas no hechas: `--jobs N` para descargar GPs en paralelo; renombrar la carpeta local.
