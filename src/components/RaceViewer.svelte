<script lang="ts">
  import { onMount } from 'svelte';
  import LineChart, { type Series } from './LineChart.svelte';
  import EnvChips from './EnvChips.svelte';
  import { getMeta, getRace, getEnvIndex, readParam, writeParams, href, type Meta, type RaceData, type RaceDriver, type Env } from '../lib/data';
  import { median } from '../lib/stats';
  import * as f from '../lib/format';

  const MAX = 4;
  const COLORS = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)'];

  let meta = $state<Meta | null>(null);
  let year = $state<number | null>(null);
  let rd = $state<number | null>(null);
  let race = $state<RaceData | null>(null);
  let loading = $state(false);
  let error = $state('');
  let sel = $state<{ ref: string; slot: number }[]>([]);
  let clean = $state(true);
  let initialSel: string[] = [];
  let envIdx = $state<Record<string, Env>>({});

  onMount(async () => {
    try {
      meta = await getMeta();
      getEnvIndex().then((e) => (envIdx = e)).catch(() => {});
      const withLaps = meta.races.filter((r) => r[4]);
      const y = +(readParam('y')[0] ?? 0);
      const r = +(readParam('r')[0] ?? 0);
      const found = withLaps.find((x) => x[0] === y && x[1] === r) ?? withLaps[withLaps.length - 1];
      initialSel = readParam('p');
      year = found[0];
      rd = found[1];
    } catch (e) {
      error = (e as Error).message;
    }
  });

  const races = $derived((meta?.races ?? []).filter((r) => r[4]));
  const years = $derived([...new Set(races.map((r) => r[0]))].reverse());
  const ofYear = $derived(races.filter((r) => r[0] === year));

  function setYear(y: number) {
    year = y;
    const list = races.filter((r) => r[0] === y);
    rd = list[list.length - 1]?.[1] ?? null;
  }

  $effect(() => {
    if (year === null || rd === null) return;
    const y = year, r = rd;
    loading = true;
    getRace(y, r)
      .then((data) => {
        if (year !== y || rd !== r) return;
        race = data;
        const pool = initialSel.length ? initialSel : data.drivers.slice(0, 3).map((d) => d.r);
        initialSel = [];
        sel = pool.filter((p) => data.drivers.some((d) => d.r === p)).slice(0, MAX).map((ref, i) => ({ ref, slot: i }));
        error = '';
      })
      .catch((e) => (error = e.message))
      .finally(() => (loading = false));
  });

  $effect(() => {
    if (race) writeParams({ y: race.y, r: race.rd, p: sel.map((s) => s.ref).join(',') });
  });

  function toggle(ref: string) {
    if (sel.some((s) => s.ref === ref)) sel = sel.filter((s) => s.ref !== ref);
    else if (sel.length < MAX) {
      const used = new Set(sel.map((s) => s.slot));
      sel = [...sel, { ref, slot: [0, 1, 2, 3].find((i) => !used.has(i)) ?? 0 }];
    }
  }

  const colorOf = $derived(new Map(sel.map((s) => [s.ref, COLORS[s.slot]])));
  const short = (d: RaceDriver) => d.c || d.nm.split(' ').slice(-1)[0];
  const laps = $derived(race ? Math.max(...race.drivers.map((d) => d.p.length)) : 0);

  // Métricas por piloto calculadas de las vueltas
  const rows = $derived.by(() => {
    if (!race) return [];
    const paces = race.drivers.map((d) => d.pace).filter((p): p is number => !!p);
    const bestPace = paces.length ? Math.min(...paces) : null;
    return race.drivers.map((d) => {
      const pits = new Set(d.pit);
      const cl = d.ms.filter((ms, i): ms is number => !!ms && i > 0 && !pits.has(i + 1) && !pits.has(i));
      const med = median(cl);
      const cleaned = med ? cl.filter((x) => x <= med * 1.07) : [];
      const m = cleaned.length ? cleaned.reduce((a, b) => a + b, 0) / cleaned.length : null;
      const sd = m ? Math.sqrt(cleaned.reduce((a, b) => a + (b - m) ** 2, 0) / cleaned.length) : null;
      const valid = d.ms.filter((x): x is number => !!x);
      return {
        d,
        best: valid.length ? Math.min(...valid) : null,
        gap: d.pace && bestPace ? (d.pace / bestPace - 1) * 100 : null,
        sd,
        gained: d.g && d.f ? d.g - d.f : null,
      };
    });
  });

  const posSeries = $derived<Series[]>(
    race
      ? [
          ...race.drivers.filter((d) => !colorOf.has(d.r)).map((d) => ({
            id: d.r, label: d.nm, color: 'var(--muted-series)', muted: true,
            points: d.p.map((p, i) => ({ x: i + 1, y: p })),
          })),
          ...sel.map((s) => {
            const d = race!.drivers.find((x) => x.r === s.ref)!;
            return {
              id: d.r, label: d.nm, short: short(d), color: COLORS[s.slot],
              points: d.p.map((p, i) => ({ x: i + 1, y: p, label: `Vuelta ${i + 1}${d.pit.includes(i + 1) ? ' · entra a boxes' : ''}` })),
            };
          }),
        ]
      : [],
  );

  // Diferencia con el líder acumulada, vuelta a vuelta
  const gapSeries = $derived.by<Series[]>(() => {
    if (!race) return [];
    const cum = new Map<string, (number | null)[]>();
    for (const d of race.drivers) {
      let t = 0;
      let okk = true;
      cum.set(d.r, d.ms.map((ms) => { if (!ms) okk = false; if (!okk) return null; t += ms; return t; }));
    }
    const leader = Array.from({ length: laps }, (_, i) => {
      let m = Infinity;
      for (const c of cum.values()) if (c[i] != null && c[i]! < m) m = c[i]!;
      return Number.isFinite(m) ? m : null;
    });
    return sel.map((s) => {
      const d = race!.drivers.find((x) => x.r === s.ref)!;
      const c = cum.get(d.r)!;
      return {
        id: d.r, label: d.nm, short: short(d), color: COLORS[s.slot],
        points: c.map((v, i) => ({ x: i + 1, y: v != null && leader[i] != null ? (v - leader[i]!) / 1000 : null, label: `Vuelta ${i + 1}` })),
      };
    });
  });

  const lapSeries = $derived.by<Series[]>(() => {
    if (!race) return [];
    return sel.map((s) => {
      const d = race!.drivers.find((x) => x.r === s.ref)!;
      const valid = d.ms.filter((x): x is number => !!x);
      const med = median(valid) ?? 0;
      const pits = new Set(d.pit);
      return {
        id: d.r, label: d.nm, short: short(d), color: COLORS[s.slot],
        points: d.ms.map((ms, i) => ({
          x: i + 1,
          y: ms && (!clean || (ms <= med * 1.07 && i > 0 && !pits.has(i + 1) && !pits.has(i))) ? ms / 1000 : null,
          label: `Vuelta ${i + 1}${pits.has(i + 1) ? ' · in-lap' : pits.has(i) ? ' · out-lap' : ''}`,
        })),
      };
    });
  });
</script>

<section class="card controls">
  {#if error}<p class="err" role="alert">{error}</p>{/if}
  <label>
    <span class="eyebrow">Temporada</span>
    <select value={year} onchange={(e) => setYear(+(e.currentTarget as HTMLSelectElement).value)}>
      {#each years as y (y)}<option value={y}>{y}</option>{/each}
    </select>
  </label>
  <label class="grow">
    <span class="eyebrow">Gran Premio</span>
    <select bind:value={rd}>
      {#each ofYear as r (r[1])}<option value={r[1]}>R{r[1]} · {r[2]}</option>{/each}
    </select>
  </label>
  {#if race}
    <div class="envrow"><EnvChips env={envIdx[`${race.y}-${race.rd}`]} label="Carrera" /></div>
    <p class="meta">{race.cn} · {new Date(race.dt + 'T12:00:00').toLocaleDateString('es-AR', { day: 'numeric', month: 'long', year: 'numeric' })} · {laps} vueltas{#if race.y >= 2018} · <a href={href(`telemetria/?y=${race.y}&r=${race.rd}`)}>ver telemetría →</a>{/if}</p>
  {/if}
</section>

{#if race}
  <div class:loading>
    <p class="hint">Elegí hasta {MAX} pilotos tocando su fila en la tabla. Seleccionados:
      {#each sel as s (s.ref)}
        {@const d = race.drivers.find((x) => x.r === s.ref)}
        {#if d}<button class="chip" type="button" onclick={() => toggle(s.ref)}><span class="dot" style:background={COLORS[s.slot]}></span>{d.nm} ×</button>{/if}
      {/each}
    </p>

    <div class="grid grid-2">
      <section class="card wide">
        <header><h3>Posiciones vuelta a vuelta</h3><p>en gris, el resto de la grilla</p></header>
        <LineChart series={posSeries} invert yMin={1} xTitle="vuelta" yTitle="Posición" yFmt={(v) => `P${Math.round(v)}`} dots={false} height={340} />
      </section>
      <section class="card">
        <header><h3>Diferencia con el líder</h3><p>tiempo acumulado</p></header>
        <LineChart series={gapSeries} invert yMin={0} xTitle="vuelta" yTitle="Segundos detrás del primero" yFmt={(v) => `+${f.dec1(v)} s`} yTickFmt={(v) => `${f.int(v)} s`} dots={false} />
      </section>
      <section class="card">
        <header>
          <h3>Tiempos por vuelta</h3>
          <label class="tog"><input type="checkbox" bind:checked={clean} /> sólo vueltas limpias</label>
        </header>
        <LineChart series={lapSeries} xTitle="vuelta" yTitle="Tiempo de vuelta" yFmt={(v) => f.lap(v * 1000)} yTickFmt={(v) => f.lap(v * 1000).replace(/,\d+$/, '')} dots={false} />
      </section>
    </div>

    <h2 class="section-title">Ritmo de carrera</h2>
    <section class="card">
      <div class="table-wrap">
        <table class="rt">
          <thead>
            <tr>
              <th class="n">Pos</th><th>Piloto</th><th>Equipo</th><th class="n">Largó</th><th class="n">+/−</th>
              <th class="n">Ritmo (mediana)</th><th class="n">vs. mejor</th><th class="n">Dispersión</th><th class="n">Mejor vuelta</th><th class="n">Paradas</th>
            </tr>
          </thead>
          <tbody>
            {#each rows as r (r.d.r)}
              {@const c = colorOf.get(r.d.r)}
              <tr class:on={!!c} onclick={() => toggle(r.d.r)} tabindex="0" onkeydown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle(r.d.r))} aria-pressed={!!c}>
                <td class="n">{r.d.f ?? 'NC'}</td>
                <td><span class="dot" style:background={c ?? 'transparent'}></span> <a href={href(`piloto/${r.d.r}/`)} onclick={(e) => e.stopPropagation()}>{r.d.nm}</a>{#if !r.d.f}<span class="muted"> · {r.d.d}</span>{/if}</td>
                <td class="muted">{r.d.t}</td>
                <td class="n">{r.d.g || 'Pit'}</td>
                <td class="n">{f.signedInt(r.gained)}</td>
                <td class="n">{f.lap(r.d.pace)}</td>
                <td class="n">{r.gap === 0 ? 'mejor' : f.signedPct(r.gap)}</td>
                <td class="n">{r.sd ? `± ${f.dec2(r.sd / 1000)} s` : '—'}</td>
                <td class="n">{f.lap(r.best)}</td>
                <td class="n">{r.d.pit.length || '—'}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
      <p class="note">Ritmo = mediana de vueltas limpias (sin vuelta 1, sin in/out-laps ni safety car). Dispersión = desvío estándar de esas vueltas: menor es más consistente. Requiere haber completado al menos la mitad de la carrera.</p>
    </section>
  </div>
{:else if !error}
  <p class="muted">Cargando…</p>
{/if}

<style>
  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: 1rem;
    align-items: end;
  }
  .controls label {
    display: grid;
    gap: 0.3rem;
  }
  .grow {
    flex: 1 1 260px;
  }
  .envrow {
    order: 10;
    flex-basis: 100%;
  }
  .envrow :global(.env) {
    margin-top: 0;
  }
  .meta {
    color: var(--text-secondary);
    font-size: 0.9rem;
    padding-bottom: 0.5rem;
  }
  .err {
    color: var(--accent);
    width: 100%;
  }
  .hint {
    margin: 1rem 0;
    color: var(--text-muted);
    font-size: 0.88rem;
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
    align-items: center;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    border: 1px solid var(--line);
    background: var(--surface-2);
    color: var(--text-primary);
    border-radius: 999px;
    padding: 0.2rem 0.6rem;
    font: inherit;
    font-size: 0.82rem;
    cursor: pointer;
  }
  .dot {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
  }
  .wide {
    grid-column: 1 / -1;
  }
  .tog {
    font-size: 0.82rem;
    color: var(--text-secondary);
    display: flex;
    gap: 0.35rem;
    align-items: center;
  }
  .rt tbody tr {
    cursor: pointer;
  }
  .rt tr.on td {
    background: color-mix(in oklab, var(--text-primary) 5%, transparent);
    font-weight: 600;
  }
  .rt a {
    text-decoration: none;
  }
  .rt a:hover {
    text-decoration: underline;
  }
  .note {
    margin-top: 0.8rem;
  }
</style>
