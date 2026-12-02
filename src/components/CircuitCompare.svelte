<script lang="ts">
  import { onMount } from 'svelte';
  import LineChart, { type Series } from './LineChart.svelte';
  import Picker from './Picker.svelte';
  import Photo from './Photo.svelte';
  import { getMeta, getCircuit, getCircuitsModern, readParam, writeParams, href, type Meta, type Circuit, type CircuitModern } from '../lib/data';
  import { circuitStats } from '../lib/stats';
  import * as f from '../lib/format';

  const MAX = 4;
  const COLORS = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)'];

  let meta = $state<Meta | null>(null);
  let sel = $state<{ ref: string; slot: number }[]>([]);
  let loaded = $state<Record<string, Circuit>>({});
  let error = $state('');
  let mode = $state<'abs' | 'rel'>('abs');
  let tab = $state<string | null>(null);
  let modern = $state<Record<string, CircuitModern>>({});

  onMount(async () => {
    try {
      meta = await getMeta();
      getCircuitsModern().then((m) => (modern = m)).catch(() => {});
      const init = readParam('c');
      for (const r of (init.length ? init : ['monza', 'monaco', 'spa']).slice(0, MAX)) add(r);
    } catch (e) {
      error = (e as Error).message;
    }
  });

  const byRef = $derived(new Map((meta?.circuits ?? []).map((c) => [c[0], c])));
  const driverName = $derived(new Map((meta?.drivers ?? []).map((d) => [d[0], d[1]])));
  const dn = (r: string | null) => (r ? (driverName.get(r) ?? r) : '—');
  const items = $derived(
    (meta?.circuits ?? []).map((c) => ({
      id: c[0],
      label: c[1],
      sub: `${f.flag(c[4])} ${c[2]}, ${c[3]}`,
      badge: `${c[7]} GP · ${c[8]}–${c[9]}`,
    })),
  );

  function add(ref: string) {
    if (meta && !byRef.has(ref)) return;
    if (sel.some((s) => s.ref === ref) || sel.length >= MAX) return;
    const used = new Set(sel.map((s) => s.slot));
    sel = [...sel, { ref, slot: [0, 1, 2, 3].find((i) => !used.has(i)) ?? 0 }];
    getCircuit(ref)
      .then((c) => (loaded = { ...loaded, [ref]: c }))
      .catch((e) => (error = e.message));
  }
  function remove(ref: string) {
    sel = sel.filter((s) => s.ref !== ref);
  }
  $effect(() => {
    if (meta) writeParams({ c: sel.map((s) => s.ref).join(',') });
  });

  const circs = $derived(
    sel.filter((s) => loaded[s.ref]).map((s) => {
      const c = loaded[s.ref];
      return { ...s, c, color: COLORS[s.slot], short: c.loc, st: circuitStats(c) };
    }),
  );
  const chips = $derived(sel.map((s) => ({ id: s.ref, label: byRef.get(s.ref)?.[2] ?? s.ref, color: COLORS[s.slot] })));
  const current = $derived(circs.find((c) => c.ref === tab) ?? circs[0]);

  function timeSeries(key: 'pt' | 'fl'): Series[] {
    return circs.map((x) => {
      const vals = x.c.races.map((r) => r[key]).filter((v): v is number => !!v);
      const rec = vals.length ? Math.min(...vals) : null;
      return {
        id: x.ref,
        label: x.c.name,
        short: x.short,
        color: x.color,
        points: x.c.races.map((r) => ({
          x: r.y,
          y: r[key] ? (mode === 'abs' ? r[key]! / 1000 : ((r[key]! / rec!) - 1) * 100) : null,
          label: `${r.y} · ${key === 'pt' ? dn(r.p) : dn(r.fld)}`,
        })),
      };
    });
  }
  const poleSeries = $derived(timeSeries('pt'));
  const flSeries = $derived(timeSeries('fl'));
  const finSeries = $derived(
    circs.map((x) => ({
      id: x.ref, label: x.c.name, short: x.short, color: x.color,
      points: x.c.races.map((r) => ({ x: r.y, y: r.st ? (r.fin / r.st) * 100 : null, label: `${r.y} · ${r.fin}/${r.st} llegaron` })),
    })),
  );
  const mvSeries = $derived(
    circs.map((x) => ({
      id: x.ref, label: x.c.name, short: x.short, color: x.color,
      points: x.c.races.map((r) => ({ x: r.y, y: r.mv, label: `${r.y} · ganó ${dn(r.w)} desde P${r.wg ?? '?'}` })),
    })),
  );

  const lapFmt = (v: number) => (mode === 'abs' ? f.lap(v * 1000) : `+${f.dec2(v)} %`);
  const lapTick = (v: number) => (mode === 'abs' ? f.lap(v * 1000).replace(/,\d+$/, '') : `+${f.dec1(v)} %`);

  const deg = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${f.dec1(v)} °C`);
  const pc = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v} %`);
  const M = (x: (typeof circs)[number]) => modern[x.ref];
  const modernRows: { label: string; get: (x: (typeof circs)[number]) => string }[] = [
    { label: 'Longitud', get: (x) => (M(x)?.len ? `${f.dec2(M(x)!.len! / 1000)} km` : '—') },
    { label: 'Curvas', get: (x) => String(M(x)?.corners ?? '—') },
    { label: 'Altitud', get: (x) => (x.c.alt !== null ? `${f.int(x.c.alt)} m` : '—') },
    { label: 'Velocidad punta récord', get: (x) => (M(x)?.vmax ? `${f.int(M(x)!.vmax!.v)} km/h (${M(x)!.vmax!.y})` : '—') },
    { label: 'Velocidad media de la pole', get: (x) => (M(x)?.poleSpeed ? `${f.int(M(x)!.poleSpeed)} km/h` : '—') },
    { label: '% de la vuelta a fondo', get: (x) => (M(x)?.fullThr ? `${f.int(M(x)!.fullThr)} %` : '—') },
    { label: 'Frenadas por vuelta', get: (x) => String(M(x)?.brakes ?? '—') },
    { label: 'Probabilidad de Safety Car', get: (x) => pc(M(x)?.pSC) },
    { label: 'Probabilidad de VSC', get: (x) => pc(M(x)?.pVSC) },
    { label: 'Probabilidad de bandera roja', get: (x) => pc(M(x)?.pRed) },
    { label: 'Carreras con lluvia', get: (x) => pc(M(x)?.pRain) },
    { label: 'Temperatura de pista (media)', get: (x) => deg(M(x)?.track) },
    { label: 'Temperatura del aire (media)', get: (x) => deg(M(x)?.air) },
    { label: 'Paradas por piloto', get: (x) => (M(x)?.stops != null ? f.dec1(M(x)!.stops) : '—') },
  ];
  const rows: { label: string; get: (x: (typeof circs)[number]) => string }[] = [
    { label: 'Grandes Premios', get: (x) => f.int(x.st.races) },
    { label: 'Primera / última edición', get: (x) => `${x.st.first} / ${x.st.last}` },
    { label: 'Ganadores distintos', get: (x) => f.int(x.st.distinctWinners) },
    { label: 'Máximo ganador', get: (x) => (x.st.topDrivers[0] ? `${dn(x.st.topDrivers[0][0])} (${x.st.topDrivers[0][1]})` : '—') },
    { label: 'Equipo más ganador', get: (x) => (x.st.topTeams[0] ? `${x.st.topTeams[0][0]} (${x.st.topTeams[0][1]})` : '—') },
    { label: '% ganó el poleman', get: (x) => f.pct(x.st.poleWinPct) },
    { label: 'Grilla media del ganador', get: (x) => f.dec1(x.st.avgWinGrid) },
    { label: 'Victoria desde más atrás', get: (x) => (x.st.worstWinGrid ? `P${x.st.worstWinGrid.g} · ${dn(x.st.worstWinGrid.w)} ${x.st.worstWinGrid.y}` : '—') },
    { label: 'Cambio medio de posición por piloto', get: (x) => f.dec2(x.st.moves) },
    { label: '% de autos que llegan', get: (x) => f.pct(x.st.finishRate) },
    { label: 'Mejor vuelta de clasificación', get: (x) => (x.st.poleRecord ? `${f.lap(x.st.poleRecord.ms)} · ${x.st.poleRecord.y}` : '—') },
    { label: 'Récord de vuelta en carrera', get: (x) => (x.st.lapRecord ? `${f.lap(x.st.lapRecord.ms)} · ${dn(x.st.lapRecord.who)} ${x.st.lapRecord.y}` : '—') },
  ];
</script>

<section class="card controls">
  {#if error}<p class="err" role="alert">{error}</p>{/if}
  <Picker
    {items}
    selected={chips}
    max={MAX}
    placeholder={meta ? 'Agregá un circuito: Interlagos, Suzuka, Silverstone…' : 'Cargando circuitos…'}
    onadd={add}
    onremove={remove}
  />
  <p class="note">Ojo: muchos circuitos cambiaron de trazado con los años. Un salto brusco en los tiempos suele ser un cambio de layout o de reglamento, no de ritmo.</p>
</section>

{#if !circs.length}
  <p class="muted pad">{sel.length ? 'Cargando…' : 'Elegí al menos un circuito.'}</p>
{:else}
  <div class="cards fade-in">
    {#each circs as x (x.ref)}
      <article class="ccard" style:--c={x.color}>
        <Photo img={x.c.img} name={x.c.name} kind="c" size="md" />
        <p class="eyebrow">{f.flag(x.c.cc)} {x.c.loc}, {x.c.country}</p>
        <h3><a href={href(`circuito/${x.ref}/`)}>{x.c.name}</a></h3>
        <div class="mini">
          <div><b>{x.st.races}</b><span>GP</span></div>
          <div><b>{f.pct(x.st.poleWinPct).replace(' ', '')}</b><span>pole → victoria</span></div>
          <div><b>{x.st.poleRecord ? f.lap(x.st.poleRecord.ms) : '—'}</b><span>mejor vuelta</span></div>
        </div>
      </article>
    {/each}
  </div>

  <h2 class="section-title">Comparativa</h2>
  <section class="card">
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Métrica</th>
            {#each circs as x (x.ref)}<th scope="col"><span class="dot" style:background={x.color}></span> {x.short}</th>{/each}
          </tr>
        </thead>
        <tbody>
          <tr class="grp"><th colspan={circs.length + 1} scope="colgroup">Historia</th></tr>
          {#each rows as r (r.label)}
            <tr>
              <td>{r.label}</td>
              {#each circs as x (x.ref)}<td class="num">{r.get(x)}</td>{/each}
            </tr>
          {/each}
        </tbody>
        {#if Object.keys(modern).length}
          <tbody>
            <tr class="grp"><th colspan={circs.length + 1} scope="colgroup">Era moderna <span>· velocidad, incidentes y clima desde 2018</span></th></tr>
            {#each modernRows as r (r.label)}
              <tr>
                <td>{r.label}</td>
                {#each circs as x (x.ref)}<td class="num">{r.get(x)}</td>{/each}
              </tr>
            {/each}
          </tbody>
        {/if}
      </table>
    </div>
  </section>

  <h2 class="section-title">Velocidad a través de las eras</h2>
  <div class="bar">
    <div class="seg" role="group" aria-label="Escala de tiempos">
      <button type="button" aria-pressed={mode === 'abs'} onclick={() => (mode = 'abs')}>Tiempo absoluto</button>
      <button type="button" aria-pressed={mode === 'rel'} onclick={() => (mode = 'rel')}>% sobre el récord del circuito</button>
    </div>
  </div>
  <div class="grid grid-2">
    <section class="card">
      <header><h3>Vuelta de pole</h3><p>↓ más rápido</p></header>
      <LineChart series={poleSeries} xTitle="año" yTitle={mode === 'abs' ? 'Mejor vuelta de clasificación' : '% sobre la mejor vuelta histórica'} yFmt={lapFmt} yTickFmt={lapTick} dots={false} empty="Sin tiempos de clasificación registrados." />
    </section>
    <section class="card">
      <header><h3>Vuelta rápida en carrera</h3><p>↓ más rápido</p></header>
      <LineChart series={flSeries} xTitle="año" yTitle={mode === 'abs' ? 'Vuelta más rápida del GP' : '% sobre la mejor vuelta histórica'} yFmt={lapFmt} yTickFmt={lapTick} dots={false} empty="Sin vueltas rápidas registradas." />
    </section>
    <section class="card">
      <header><h3>Acción en pista</h3><p>posiciones ganadas o perdidas por piloto (promedio)</p></header>
      <LineChart series={mvSeries} xTitle="año" yTitle="Cambio medio grilla → llegada" yFmt={f.dec2} dots={false} />
    </section>
    <section class="card">
      <header><h3>Confiabilidad</h3><p>% de autos que llegaron al final</p></header>
      <LineChart series={finSeries} xTitle="año" yTitle="% de llegada" yFmt={f.pct} yTickFmt={(v) => `${f.int(v)} %`} yMin={0} yMax={100} dots={false} />
    </section>
  </div>

  <h2 class="section-title">Todas las ediciones</h2>
  <section class="card">
    <header>
      <div class="seg" role="tablist">
        {#each circs as x (x.ref)}
          <button type="button" role="tab" aria-selected={current?.ref === x.ref} aria-pressed={current?.ref === x.ref} onclick={() => (tab = x.ref)}>{x.short}</button>
        {/each}
      </div>
    </header>
    {#if current}
      <div class="table-wrap tall">
        <table>
          <thead>
            <tr>
              <th>Año</th><th>Ganador</th><th>Equipo</th><th class="n">Largó</th><th>Pole</th>
              <th class="n">Pole</th><th class="n">V. rápida</th><th class="n">Vueltas</th><th class="n">Llegaron</th><th></th>
            </tr>
          </thead>
          <tbody>
            {#each [...current.c.races].reverse() as r (r.y + '-' + r.rd)}
              <tr>
                <td class="num">{r.y}</td>
                <td><a href={href(`piloto/${r.w}/`)}>{dn(r.w)}</a></td>
                <td class="muted">{r.wt ?? '—'}</td>
                <td class="n">{r.wg ? `P${r.wg}` : '—'}</td>
                <td>{dn(r.p)}</td>
                <td class="n">{f.lap(r.pt)}</td>
                <td class="n">{f.lap(r.fl)}</td>
                <td class="n">{r.laps ?? '—'}</td>
                <td class="n">{r.fin}/{r.st}</td>
                <td>{#if r.y >= 1996}<a class="lk" href={href(`carrera/?y=${r.y}&r=${r.rd}`)}>vuelta a vuelta</a>{/if}{#if r.y >= 2018} · <a class="lk" href={href(`telemetria/?y=${r.y}&r=${r.rd}`)}>telemetría</a>{/if}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
  </section>
{/if}

<style>
  .controls {
    display: grid;
    gap: 0.7rem;
  }
  .err {
    color: var(--accent);
  }
  .pad {
    padding: 2rem 0;
  }
  .cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
    gap: 1rem;
    margin-top: 1rem;
  }
  .ccard {
    position: relative;
    background: var(--surface-1);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 1rem 1.1rem 1rem 1.3rem;
    overflow: hidden;
  }
  .ccard::before {
    content: '';
    position: absolute;
    inset: 0 auto 0 0;
    width: 4px;
    background: var(--c);
  }
  .ccard h3 {
    font-size: 1.05rem;
    margin: 0.15rem 0 0.7rem;
  }
  .ccard :global(.ph) {
    margin-bottom: 0.8rem;
  }
  .grp th {
    padding-top: 1.1rem;
    color: var(--text-primary);
    font-size: 0.75rem;
    position: static;
  }
  .grp th span {
    color: var(--text-muted);
    text-transform: none;
    letter-spacing: 0;
    font-weight: 500;
  }
  .ccard h3 a {
    text-decoration: none;
  }
  .mini {
    display: grid;
    grid-template-columns: repeat(3, auto);
    gap: 0.75rem;
    justify-content: start;
  }
  .mini b {
    display: block;
    font-size: 1.2rem;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
  }
  .mini span {
    font-size: 0.68rem;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.06em;
  }
  .dot {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
  }
  .bar {
    margin-bottom: 1rem;
  }
  .tall {
    max-height: 560px;
  }
  td a {
    text-decoration: none;
  }
  td a:hover {
    text-decoration: underline;
  }
  .lk {
    color: var(--text-muted);
    font-size: 0.8rem;
  }
</style>
