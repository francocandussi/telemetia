<script lang="ts">
  import { onMount } from 'svelte';
  import LineChart, { type Series } from './LineChart.svelte';
  import Picker from './Picker.svelte';
  import Photo from './Photo.svelte';
  import { getMeta, getDriver, readParam, writeParams, href, type Meta, type Driver } from '../lib/data';
  import { careerStats, seasonSeries, cumulativeWins, headToHead, type XMode, type CareerStats } from '../lib/stats';
  import * as f from '../lib/format';

  const MAX = 4;
  const COLORS = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)'];

  let meta = $state<Meta | null>(null);
  /** selección estable: el color sigue al piloto, no al orden */
  let sel = $state<{ ref: string; slot: number }[]>([]);
  let loaded = $state<Record<string, Driver>>({});
  let error = $state('');
  let xMode = $state<XMode>('race');
  let fromYear = $state<number | null>(null);
  let toYear = $state<number | null>(null);

  onMount(async () => {
    try {
      meta = await getMeta();
      const init = readParam('p');
      const start = init.length ? init : ['hamilton', 'michael_schumacher', 'senna'];
      for (const r of start.slice(0, MAX)) add(r);
      const d = readParam('desde')[0];
      const h = readParam('hasta')[0];
      if (d) fromYear = +d;
      if (h) toYear = +h;
    } catch (e) {
      error = (e as Error).message;
    }
  });

  const byRef = $derived(new Map((meta?.drivers ?? []).map((d) => [d[0], d])));
  const items = $derived(
    (meta?.drivers ?? []).map((d) => ({
      id: d[0],
      label: d[1],
      sub: `${f.flag(d[3])} ${d[4]}–${d[5]}`,
      search: d[2],
      badge: d[10] ? `${d[10]}× campeón` : d[7] ? `${d[7]} victorias` : '',
    })),
  );

  function add(ref: string) {
    if (!byRef.has(ref) && meta) return;
    if (sel.some((s) => s.ref === ref) || sel.length >= MAX) return;
    const used = new Set(sel.map((s) => s.slot));
    const slot = [0, 1, 2, 3].find((i) => !used.has(i)) ?? 0;
    sel = [...sel, { ref, slot }];
    getDriver(ref)
      .then((d) => (loaded = { ...loaded, [ref]: d }))
      .catch((e) => (error = e.message));
  }
  function remove(ref: string) {
    sel = sel.filter((s) => s.ref !== ref);
  }

  $effect(() => {
    if (!meta) return;
    writeParams({ p: sel.map((s) => s.ref).join(','), desde: fromYear, hasta: toYear });
  });

  const drivers = $derived(
    sel
      .filter((s) => loaded[s.ref])
      .map((s) => {
        const d = loaded[s.ref];
        const surname = d.name.split(' ').slice(1).join(' ') || d.name;
        return { ...s, d, color: COLORS[s.slot], short: surname };
      }),
  );
  const chips = $derived(
    sel.map((s) => ({ id: s.ref, label: byRef.get(s.ref)?.[1] ?? s.ref, color: COLORS[s.slot] })),
  );

  const lo = $derived(fromYear ?? -Infinity);
  const hi = $derived(toYear ?? Infinity);
  const stats = $derived(drivers.map((x) => ({ ...x, s: careerStats(x.d, lo, hi) })));
  const seasons = $derived(
    drivers.map((x) => ({ ...x, ss: seasonSeries(x.d).filter((s) => s.y >= lo && s.y <= hi) })),
  );

  function mk(fn: (x: (typeof seasons)[number]) => { x: number; y: number | null; label?: string }[]): Series[] {
    return seasons.map((x) => ({ id: x.ref, label: x.d.name, short: x.short, color: x.color, points: fn(x) }));
  }

  const cumSeries = $derived(
    drivers.map((x) => ({
      id: x.ref,
      label: x.d.name,
      short: x.short,
      color: x.color,
      points: cumulativeWins(x.d, xMode).map((p) => ({ ...p, label: `${xMode === 'age' ? `${Math.floor(p.x)} años · ` : xMode === 'race' ? `Carrera ${p.x} · ` : ''}${p.label}` })),
    })),
  );
  const champSeries = $derived(mk((x) => x.ss.map((s) => ({ x: s.y, y: s.cp, label: `${s.y} · ${s.teams.join(' / ')}` }))));
  const paceSeries = $derived(mk((x) => x.ss.map((s) => ({ x: s.y, y: s.pace, label: `${s.y} · ${s.teams.join(' / ')}` }))));
  const qSeries = $derived(mk((x) => x.ss.map((s) => ({ x: s.y, y: s.qgap, label: `${s.y} · ${s.teams.join(' / ')}` }))));
  const tmSeries = $derived(mk((x) => x.ss.map((s) => ({ x: s.y, y: s.tmQ, label: `${s.y} · ${s.teams.join(' / ')}` }))));
  const ptsSeries = $derived(mk((x) => x.ss.map((s) => ({ x: s.y, y: s.modernPerStart, label: `${s.y} · ${s.teams.join(' / ')}` }))));

  type Row = { label: string; get: (s: CareerStats, d: Driver) => number | null; fmt: (v: number | null) => string; better: 'hi' | 'lo' | null; hint?: string };
  const groups: { title: string; note?: string; rows: Row[] }[] = [
    {
      title: 'Palmarés',
      rows: [
        { label: 'Títulos', get: (s) => s.titles, fmt: f.int, better: 'hi' },
        { label: 'Temporadas', get: (s) => s.seasons, fmt: f.int, better: null },
        { label: 'Carreras largadas', get: (s) => s.starts, fmt: f.int, better: null },
        { label: 'Victorias', get: (s) => s.wins, fmt: f.int, better: 'hi' },
        { label: '% de victorias', get: (s) => s.winPct, fmt: f.pct, better: 'hi' },
        { label: 'Podios', get: (s) => s.podiums, fmt: f.int, better: 'hi' },
        { label: '% de podios', get: (s) => s.podPct, fmt: f.pct, better: 'hi' },
        { label: 'Poles', get: (s) => s.poles, fmt: f.int, better: 'hi' },
        { label: '% de poles', get: (s) => s.polePct, fmt: f.pct, better: 'hi' },
        { label: 'Vueltas rápidas', get: (s) => s.fl, fmt: f.int, better: 'hi', hint: 'Registradas desde 2004' },
        { label: 'Puntos oficiales', get: (s) => s.points, fmt: f.int, better: null, hint: 'Cada era tuvo su sistema: no comparables' },
      ],
    },
    {
      title: 'Hitos',
      rows: [
        { label: 'Edad en el debut', get: (_s, d) => d.firsts?.debut?.age ?? null, fmt: (v) => (v === null ? '—' : `${v} años`), better: null },
        { label: 'Edad en su primera victoria', get: (_s, d) => d.firsts?.win?.age ?? null, fmt: (v) => (v === null ? '—' : `${v} años`), better: 'lo' },
        { label: 'Año de la primera victoria', get: (_s, d) => d.firsts?.win?.y ?? null, fmt: (v) => (v === null ? '—' : String(v)), better: null },
      ],
    },
    {
      title: 'Rendimiento normalizado',
      note: 'Comparable entre épocas',
      rows: [
        { label: 'Puntos por carrera (sistema 2010+)', get: (s) => s.modernPerStart, fmt: f.dec2, better: 'hi', hint: '25-18-15-12-10-8-6-4-2-1 aplicado a todas las carreras' },
        { label: 'Posición media de llegada', get: (s) => s.avgFinish, fmt: f.dec1, better: 'lo' },
        { label: 'Posición media de largada', get: (s) => s.avgGrid, fmt: f.dec1, better: 'lo' },
        { label: '% de abandonos', get: (s) => s.dnfPct, fmt: f.pct, better: 'lo' },
      ],
    },
    {
      title: 'Ritmo y velocidad',
      note: 'Tiempos por vuelta desde 1996 · mínimo 5 carreras con datos',
      rows: [
        { label: 'Ritmo de carrera vs. el más rápido', get: (s) => s.pace, fmt: (v) => f.signedPct(v), better: 'lo', hint: 'Mediana de vueltas limpias vs. el mejor ritmo de cada GP' },
        { label: 'Distancia a la pole', get: (s) => s.qgap, fmt: (v) => f.signedPct(v), better: 'lo' },
        { label: 'Consistencia (variación por vuelta)', get: (s) => s.cons, fmt: f.pct2, better: 'lo', hint: 'Coeficiente de variación de las vueltas limpias' },
        { label: 'Posiciones ganadas en la vuelta 1', get: (s) => s.lap1, fmt: f.signed, better: 'hi' },
        { label: 'Tiempo medio en pit lane', get: (s) => s.pit, fmt: f.secs1, better: 'lo', hint: '2011 en adelante; incluye tránsito por boxes' },
      ],
    },
    {
      title: 'Contra su compañero de equipo',
      note: 'Mismo auto: la comparación más justa',
      rows: [
        { label: 'Duelos de clasificación ganados', get: (s) => (s.tmQwin + s.tmQloss ? (s.tmQwin / (s.tmQwin + s.tmQloss)) * 100 : null), fmt: f.pct, better: 'hi' },
        { label: 'Distancia media en clasificación', get: (s) => s.tmQ, fmt: (v) => f.signedPct(v, 3), better: 'lo' },
        { label: 'Distancia media en ritmo de carrera', get: (s) => s.tmPace, fmt: (v) => f.signedPct(v, 3), better: 'lo' },
      ],
    },
  ];

  function best(r: Row): number | null {
    if (!r.better || stats.length < 2) return null;
    const vals = stats.map((x) => r.get(x.s, x.d)).filter((v): v is number => v !== null && Number.isFinite(v));
    if (vals.length < 2) return null;
    return r.better === 'hi' ? Math.max(...vals) : Math.min(...vals);
  }

  const pairs = $derived.by(() => {
    const out = [];
    for (let i = 0; i < drivers.length; i++)
      for (let j = i + 1; j < drivers.length; j++) {
        const h = headToHead(drivers[i].d, drivers[j].d);
        if (h.races) out.push({ a: drivers[i], b: drivers[j], h });
      }
    return out;
  });

  const years = $derived(meta?.seasons ?? []);
  const presets = [
    { label: 'Senna vs Prost', p: ['senna', 'prost'] },
    { label: 'Hamilton · Schumacher · Verstappen', p: ['hamilton', 'michael_schumacher', 'max_verstappen'] },
    { label: 'Fangio vs Clark vs Stewart', p: ['fangio', 'clark', 'stewart'] },
    { label: 'Alonso vs Vettel vs Räikkönen', p: ['alonso', 'vettel', 'raikkonen'] },
    { label: 'Leclerc vs Norris vs Piastri', p: ['leclerc', 'norris', 'piastri'] },
  ];
  function preset(p: string[]) {
    sel = [];
    for (const r of p) add(r);
  }
</script>

<section class="card controls">
  {#if error}<p class="err" role="alert">{error}</p>{/if}
  <Picker
    {items}
    selected={chips}
    max={MAX}
    placeholder={meta ? 'Agregá un piloto: Fangio, Senna, Hamilton…' : 'Cargando pilotos…'}
    onadd={add}
    onremove={remove}
  />
  <div class="row">
    <div class="presets" aria-label="Comparaciones rápidas">
      {#each presets as p (p.label)}
        <button type="button" class="pill" onclick={() => preset(p.p)}>{p.label}</button>
      {/each}
    </div>
    <label class="range">
      <span>Años</span>
      <select bind:value={fromYear} aria-label="Desde">
        <option value={null}>desde 1950</option>
        {#each years as y (y)}<option value={y}>{y}</option>{/each}
      </select>
      <select bind:value={toYear} aria-label="Hasta">
        <option value={null}>hasta hoy</option>
        {#each years as y (y)}<option value={y}>{y}</option>{/each}
      </select>
    </label>
  </div>
</section>

{#if !drivers.length}
  <p class="muted pad">{sel.length ? 'Cargando…' : 'Elegí al menos un piloto para empezar.'}</p>
{:else}
  <div class="cards fade-in" style:--n={drivers.length}>
    {#each stats as x (x.ref)}
      <article class="dcard" style:--c={x.color}>
        <div class="dhead">
          <Photo img={x.d.img} name={x.d.name} size="md" />
          <div>
            <p class="eyebrow">{f.flag(x.d.cc)} {f.country(x.d.cc)} · {x.d.seasons[0].y}–{x.d.seasons[x.d.seasons.length - 1].y}</p>
            <h3><a href={href(`piloto/${x.ref}/`)}>{x.d.name}</a></h3>
          </div>
        </div>
        <div class="mini">
          <div><b>{x.s.titles}</b><span>títulos</span></div>
          <div><b>{x.s.wins}</b><span>victorias</span></div>
          <div><b>{x.s.poles}</b><span>poles</span></div>
          <div><b>{x.s.starts}</b><span>carreras</span></div>
        </div>
      </article>
    {/each}
  </div>

  <h2 class="section-title">Estadísticas comparadas</h2>
  <section class="card">
    <div class="table-wrap">
      <table class="cmp">
        <thead>
          <tr>
            <th scope="col">Métrica</th>
            {#each stats as x (x.ref)}
              <th scope="col" class="n"><span class="dot" style:background={x.color}></span> {x.short}</th>
            {/each}
          </tr>
        </thead>
        {#each groups as g (g.title)}
          <tbody>
            <tr class="grp">
              <th colspan={stats.length + 1} scope="colgroup">{g.title}{#if g.note}<span> · {g.note}</span>{/if}</th>
            </tr>
            {#each g.rows as r (r.label)}
              {@const b = best(r)}
              <tr>
                <td title={r.hint}>{r.label}{#if r.hint}<sup aria-hidden="true">?</sup>{/if}</td>
                {#each stats as x (x.ref)}
                  {@const v = r.get(x.s, x.d)}
                  <td class="n" class:best={b !== null && v === b}>{r.fmt(v)}</td>
                {/each}
              </tr>
            {/each}
          </tbody>
        {/each}
      </table>
    </div>
    <p class="note">En negrita, el mejor valor de cada fila. “Vueltas limpias” excluye la vuelta 1, entradas/salidas de boxes y vueltas bajo safety car (más de 107 % de la mediana).</p>
  </section>

  {#if pairs.length}
    <h2 class="section-title">Mano a mano</h2>
    <div class="grid grid-3">
      {#each pairs as p (p.a.ref + p.b.ref)}
        {@const tot = p.h.aheadA + p.h.aheadB}
        {@const qt = p.h.qA + p.h.qB}
        <section class="card h2h">
          <header>
            <h3>{p.a.short} vs {p.b.short}</h3>
            <p>{p.h.races} carreras juntos{p.h.sameTeam ? ` · ${p.h.sameTeam} como compañeros` : ''}</p>
          </header>
          {#each [{ t: 'Terminó delante', a: p.h.aheadA, b: p.h.aheadB, tot }, { t: 'Largó/clasificó delante', a: p.h.qA, b: p.h.qB, tot: qt }] as m (m.t)}
            <p class="mlabel">{m.t}</p>
            <div class="split" role="img" aria-label="{m.t}: {p.a.short} {m.a}, {p.b.short} {m.b}">
              {#if m.tot}
                <span style:flex={m.a || 0.0001} style:background={p.a.color}></span>
                <span style:flex={m.b || 0.0001} style:background={p.b.color}></span>
              {/if}
            </div>
            <p class="splitv"><b>{m.a}</b> {p.a.short}<span class="sp"></span>{p.b.short} <b>{m.b}</b></p>
          {/each}
        </section>
      {/each}
    </div>
  {/if}

  <h2 class="section-title">Trayectoria</h2>
  <div class="grid grid-2">
    <section class="card">
      <header>
        <h3>Victorias acumuladas</h3>
        <div class="seg" role="group" aria-label="Eje horizontal">
          <button type="button" aria-pressed={xMode === 'race'} onclick={() => (xMode = 'race')}>Nº de carrera</button>
          <button type="button" aria-pressed={xMode === 'age'} onclick={() => (xMode = 'age')}>Edad</button>
          <button type="button" aria-pressed={xMode === 'year'} onclick={() => (xMode = 'year')}>Año</button>
        </div>
      </header>
      <LineChart
        series={cumSeries}
        dots={false}
        discrete={xMode === 'race'}
        step
        xTitle={xMode === 'race' ? 'carreras disputadas' : xMode === 'age' ? 'edad' : 'año'}
        yTitle="Victorias"
        yFmt={(v) => f.int(v)}
      />
    </section>
    <section class="card">
      <header><h3>Posición final en el campeonato</h3><p>↑ mejor</p></header>
      <LineChart series={champSeries} invert yMin={1} xTitle="temporada" yTitle="Posición" yFmt={(v) => `${Math.round(v)}º`} />
    </section>
    <section class="card">
      <header><h3>Puntos por carrera con el sistema actual</h3><p>misma vara para todas las eras</p></header>
      <LineChart series={ptsSeries} zero xTitle="temporada" yTitle="Puntos / carrera" yFmt={f.dec2} yTickFmt={(v) => f.int(v)} />
    </section>
  </div>

  <h2 class="section-title">Ritmo y velocidad</h2>
  <div class="grid grid-2">
    <section class="card">
      <header><h3>Ritmo de carrera vs. el más rápido</h3><p>↑ mejor · 1996+</p></header>
      <LineChart
        series={paceSeries}
        invert
        zero
        xTitle="temporada"
        yTitle="% más lento que el mejor ritmo del GP (mediana anual)"
        yFmt={(v) => f.signedPct(v)}
        yTickFmt={(v) => `${f.dec1(v)} %`}
        empty="Sin tiempos por vuelta para estos años (disponibles desde 1996)."
      />
    </section>
    <section class="card">
      <header><h3>Distancia a la pole</h3><p>↑ mejor</p></header>
      <LineChart
        series={qSeries}
        invert
        zero
        xTitle="temporada"
        yTitle="% sobre la vuelta de pole (mediana anual)"
        yFmt={(v) => f.signedPct(v)}
        yTickFmt={(v) => `${f.dec1(v)} %`}
        empty="Sin tiempos de clasificación para estos años."
      />
    </section>
    <section class="card">
      <header><h3>Contra el compañero en clasificación</h3><p>↑ más rápido que el compañero</p></header>
      <LineChart
        series={tmSeries}
        invert
        zero
        xTitle="temporada"
        yTitle="% de diferencia con el compañero (mediana anual)"
        yFmt={(v) => f.signedPct(v, 3)}
        yTickFmt={(v) => `${f.dec1(v)} %`}
        empty="Sin tiempos de clasificación para estos años."
      />
    </section>
  </div>
{/if}

<style>
  .controls {
    display: grid;
    gap: 0.9rem;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: center;
    justify-content: space-between;
  }
  .presets {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }
  .pill {
    border: 1px solid var(--line);
    background: transparent;
    color: var(--text-secondary);
    font: inherit;
    font-size: 0.8rem;
    padding: 0.3rem 0.7rem;
    border-radius: 999px;
    cursor: pointer;
  }
  .pill:hover {
    color: var(--text-primary);
    background: var(--surface-2);
  }
  .range {
    display: flex;
    gap: 0.4rem;
    align-items: center;
    font-size: 0.85rem;
    color: var(--text-muted);
  }
  .range select {
    padding: 0.3rem 0.5rem;
    font-size: 0.85rem;
  }
  .err {
    color: var(--accent);
  }
  .pad {
    padding: 2rem 0;
  }
  .cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 1rem;
    margin-top: 1rem;
  }
  .dcard {
    position: relative;
    background: var(--surface-1);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 1rem 1.1rem 1rem 1.3rem;
    overflow: hidden;
  }
  .dcard::before {
    content: '';
    position: absolute;
    inset: 0 auto 0 0;
    width: 4px;
    background: var(--c);
  }
  .dcard h3 {
    font-size: 1.2rem;
    margin: 0.15rem 0 0;
  }
  .dhead {
    display: flex;
    gap: 0.8rem;
    align-items: center;
    margin-bottom: 0.8rem;
  }
  .dcard h3 a {
    text-decoration: none;
  }
  .dcard h3 a:hover {
    text-decoration: underline;
  }
  .mini {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 0.25rem;
  }
  .mini b {
    display: block;
    font-size: 1.35rem;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
  }
  .mini span {
    font-size: 0.68rem;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.06em;
  }
  .cmp td.best {
    font-weight: 800;
    color: var(--text-primary);
    background: color-mix(in oklab, var(--text-primary) 6%, transparent);
  }
  .cmp td:not(.best).n {
    color: var(--text-secondary);
  }
  .cmp sup {
    color: var(--text-muted);
    margin-left: 0.2rem;
    cursor: help;
  }
  .cmp .grp th {
    padding-top: 1.1rem;
    color: var(--text-primary);
    font-size: 0.75rem;
    position: static;
  }
  .cmp .grp th span {
    color: var(--text-muted);
    text-transform: none;
    letter-spacing: 0;
    font-weight: 500;
  }
  .dot {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
  }
  .note {
    margin-top: 0.8rem;
  }
  .h2h .mlabel {
    font-size: 0.75rem;
    color: var(--text-muted);
    margin: 0.6rem 0 0.3rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    font-weight: 600;
  }
  .split {
    display: flex;
    gap: 2px;
    height: 12px;
    border-radius: 4px;
    overflow: hidden;
    background: var(--surface-2);
  }
  .splitv {
    display: flex;
    gap: 0.35rem;
    font-size: 0.85rem;
    margin-top: 0.3rem;
    color: var(--text-secondary);
  }
  .splitv b {
    color: var(--text-primary);
    font-variant-numeric: tabular-nums;
  }
  .sp {
    flex: 1;
  }
</style>
