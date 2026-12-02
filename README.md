# Telemetria

**Web:** https://francocandussi.github.io/telemetria/

Web para comparar históricamente pilotos y circuitos de Fórmula 1 (1950 → hoy): palmarés, rendimiento normalizado entre eras, ritmo de carrera vuelta a vuelta y telemetría de la era moderna.

## Stack

- **Astro 7** (sitio estático; cada piloto y circuito tiene su página pre-renderizada)
- **Svelte 5**: islas interactivas (comparadores y gráficos SVG propios, sin librerías de gráficos)
- **Python 3**: genera los datos como JSON estáticos, así el navegador no consulta ninguna API

## Datos

| Fuente | Qué aporta |
|---|---|
| [Jolpica F1](https://github.com/jolpica/jolpica-f1) (sucesor de Ergast) | Resultados, clasificaciones y campeonatos desde 1950, vueltas desde 1996, boxes desde 2011 |
| [TracingInsights-Archive](https://github.com/TracingInsights-Archive) (Apache-2.0, generado con FastF1) | Telemetría 2018+: velocidad, acelerador, freno, marcha, sectores, trampas de velocidad, neumáticos, clima y control de carrera (Safety Car, VSC, banderas rojas) |
| [Wikipedia](https://es.wikipedia.org) / [Wikimedia Commons](https://commons.wikimedia.org) | Fotos de pilotos y mapas de circuitos (enlazados, con autor y licencia) y resúmenes en español |

## Comandos

```bash
nvm use 22            # Node 22 LTS
npm run data          # descarga el volcado de Jolpica y regenera public/data
npm run telemetry     # baja sólo los GPs nuevos de telemetría + clima/SC (correr después de `data`)
npm run media         # fotos y resúmenes de Wikipedia (lento a propósito: 1 pedido/s)
npm run dev           # servidor de desarrollo en http://localhost:4321
npm run build         # sitio estático en dist/
npm run preview       # sirve dist/
```

Cada push a `main` compila y publica el sitio en GitHub Pages (`.github/workflows/deploy.yml`). En local el sitio va en la raíz (`http://localhost:4321/`); el workflow compila con `BASE_PATH=/telemetria` para Pages. Para otro hosting, publicar `dist/` tal cual.

## Métricas de ritmo (1996+)

- **Vueltas limpias**: sin la vuelta 1, sin las vueltas de entrada y salida de boxes, y sin las que superan el 107 % de la mediana del piloto (safety car).
- **Ritmo de carrera**: mediana de las vueltas limpias, como % sobre el mejor ritmo de ese GP.
- **Distancia al compañero**: % de diferencia en la mejor vuelta de clasificación y en el ritmo de carrera.
- **Puntos sistema 2010+**: 25-18-15-12-10-8-6-4-2-1 aplicado a todas las carreras de la historia.
- Las métricas de ritmo se muestran sólo con 5 carreras o más con datos.

## Telemetría

`scripts/build_telemetry.py` no clona los repos de TracingInsights (16–20 GB por temporada). Por cada GP baja sólo los tiempos de cada piloto, la telemetría de su vuelta más rápida de clasificación y los tiempos por vuelta de la carrera (~3 MB por GP), y guarda una versión remuestreada cada 10 m. Saltea los GPs que ya existen; `--force` regenera.

FastF1 directo ya no sirve sin una suscripción F1 TV Access (cambio de Formula 1, desde FastF1 3.9), por eso se usa este archivo público.

## Pruebas

```bash
npm test              # compila y valida datos + enlaces (tests/check_data.py)
npm run test:e2e      # 61 pruebas de uso en Firefox (tests/e2e.py)
```

`test:e2e` necesita el sitio servido (`npm run preview`) y `geckodriver --port 4444` corriendo. Usa sólo la biblioteca estándar de Python.

## Créditos y licencias de los datos

- Datos históricos: [Jolpica F1](https://github.com/jolpica/jolpica-f1) (continuación de Ergast). Sujetos a sus términos de uso.
- Fotos y textos: Wikipedia y Wikimedia Commons. Las imágenes se enlazan (no se copian) y cada una muestra su autor y licencia (CC BY, CC BY-SA, dominio público, etc.); los resúmenes son de la Wikipedia en español (CC BY-SA 4.0).
- Telemetría: [TracingInsights-Archive](https://github.com/TracingInsights-Archive), Apache-2.0, generada con [FastF1](https://github.com/theOehrly/Fast-F1).
- Proyecto no oficial, sin relación con Formula 1 ni la FIA. F1 y Formula 1 son marcas de Formula One Licensing B.V.
