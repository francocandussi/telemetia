<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import LineChart, { type Series } from './LineChart.svelte';
  import EnvChips from './EnvChips.svelte';
  import {
    getTelIndex, getTelQ, getTelR, readParam, writeParams, href,
    type TelIndexItem, type TelSession, type TelDriver, type RaceTel,
  } from '../lib/data';
  import { median } from '../lib/stats';
  import * as f from '../lib/format';

  const MAX = 4;
  const COLORS = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)'];
  const CMP: Record<string, { k: string; label: string }> = {
    SOFT: { k: 'S', label: 'Blando' },
    MEDIUM: { k: 'M', label: 'Medio' },
    HARD: { k: 'H', label: 'Duro' },
    INTERMEDIATE: { k: 'I', label: 'Intermedio' },
    WET: { k: 'W', label: 'Lluvia' },
    HYPERSOFT: { k: 'HS', label: 'Hiperblando' },
    ULTRASOFT: { k: 'US', label: 'Ultrablando' },
    SUPERSOFT: { k: 'SS', label: 'Superblando' },
    SUPERHARD: { k: 'SH', label: 'Superduro' },
  };
  const cmpKey = (c: string | null) => (c && CMP[c] ? CMP[c].k : '?');
  const cmpLabel = (c: string | null) => (c && CMP[c] ? CMP[c].label : c ?? '—');

  let index = $state<TelIndexItem[]>([]);
  let year = $state<number | null>(null);
  let rd = $state<number | null>(null);
  let mode = $state<'Q' | 'R'>('Q');
  let sessions = $state<Record<string, TelSession>>({});
  let races = $state<Record<string, RaceTel>>({});
  let picks = $state<{ y: number; rd: number; c: string; slot: number }[]>([]);
  let rPicks = $state<{ c: string; slot: number }[]>([]);
  let cursor = $state<number | null>(null);
  let clean = $state(true);
  let error = $state('');
  let loading = $state(false);

  const key = (y: number, r: number) => `${y}-${r}`;

  onMount(async () => {
    try {
      index = await getTelIndex();
      if (!index.length) return;
      const y = +(readParam('y')[0] ?? 0);
      const r = +(readParam('r')[0] ?? 0);
      const found = index.find((i) => i.y === y && i.rd === r) ?? index[index.length - 1];
      mode = readParam('m')[0] === 'R' ? 'R' : 'Q';
      const laps = readParam('l');
      for (const l of laps.slice(0, MAX)) {
        const [ly, lr, lc] = l.split('-');
        if (ly && lr && lc) await addPick(+ly, +lr, lc);
      }
      rPicks = readParam('rp').slice(0, MAX).map((c, i) => ({ c, slot: i }));
      year = found.y;
      rd = found.rd;
    } catch (e) {
      error = 'Todavía no hay telemetría generada. Corré: npm run telemetry';
    }
  });

  const years = $derived([...new Set(index.map((i) => i.y))].reverse());
  const ofYear = $derived(index.filter((i) => i.y === year));
  const current = $derived(index.find((i) => i.y === year && i.rd === rd));
  const session = $derived(year && rd ? sessions[key(year, rd)] : undefined);
  const race = $derived(year && rd ? races[key(year, rd)] : undefined);

  function setYear(y: number) {
    year = y;
    const list = index.filter((i) => i.y === y);
    rd = list[list.length - 1]?.rd ?? null;
  }

  async function loadSession(y: number, r: number) {
    const k = key(y, r);
    if (!sessions[k]) sessions = { ...sessions, [k]: await getTelQ(y, r) };
    return sessions[k];
  }

  // Carga la sesión elegida (clasificación o carrera)
  $effect(() => {
    if (year === null || rd === null) return;
    const y = year, r = rd, m = mode;
    const it = index.find((i) => i.y === y && i.rd === r);
    if (!it) return;
    untrack(() => load(y, r, m, it));
  });

  function load(y: number, r: number, m: 'Q' | 'R', it: TelIndexItem) {
    loading = true;
    const job = m === 'Q' && it.s.includes('Q')
      ? loadSession(y, r).then((s) => {
          // Si todavía no hay vueltas elegidas, arrancamos con las dos mejores
          if (!picks.length) for (const d of s.drivers.filter((x) => x.tel).slice(0, 2)) addPickSync(y, r, d.c);
        })
      : m === 'R' && it.s.includes('R')
        ? (races[key(y, r)] ? Promise.resolve(races[key(y, r)]) : getTelR(y, r)).then((data) => {
            races = { ...races, [key(y, r)]: data };
            const valid = rPicks.filter((p) => data.drivers.some((d) => d.c === p.c));
            rPicks = valid.length ? valid : data.drivers.slice(0, 3).map((d, i) => ({ c: d.c, slot: i }));
          })
        : Promise.resolve();
    job.catch((e) => (error = e.message)).finally(() => (loading = false));
  }

  $effect(() => {
    if (!index.length || year === null) return;
    writeParams({
      y: year, r: rd, m: mode === 'R' ? 'R' : null,
      l: mode === 'Q' ? picks.map((p) => `${p.y}-${p.rd}-${p.c}`).join(',') : null,
      rp: mode === 'R' ? rPicks.map((p) => p.c).join(',') : null,
    });
  });

  function freeSlot(used: number[]) {
    return [0, 1, 2, 3].find((i) => !used.includes(i)) ?? 0;
  }
  function addPickSync(y: number, r: number, c: string) {
    if (picks.some((p) => p.y === y && p.rd === r && p.c === c) || picks.length >= MAX) return;
    picks = [...picks, { y, rd: r, c, slot: freeSlot(picks.map((p) => p.slot)) }];
  }
  async function addPick(y: number, r: number, c: string) {
    try {
      await loadSession(y, r);
      addPickSync(y, r, c);
    } catch {
      /* vuelta inexistente en la URL: se ignora */
    }
  }
  function togglePick(c: string) {
    if (year === null || rd === null) return;
    const has = picks.find((p) => p.y === year && p.rd === rd && p.c === c);
    if (has) picks = picks.filter((p) => p !== has);
    else if (session?.drivers.find((d) => d.c === c)?.tel) addPickSync(year, rd, c);
  }
  function toggleRace(c: string) {
    if (rPicks.some((p) => p.c === c)) rPicks = rPicks.filter((p) => p.c !== c);
    else if (rPicks.length < MAX) rPicks = [...rPicks, { c, slot: freeSlot(rPicks.map((p) => p.slot)) }];
  }

  // ---------------- Clasificación ----------------
  type TD = TelDriver & { tel: NonNullable<TelDriver['tel']> };
  type Lap = { id: string; p: (typeof picks)[number]; s: TelSession; d: TD; color: string; short: string; long: string };
  const laps = $derived.by<Lap[]>(() => {
    const out: Lap[] = [];
    const multi = new Set(picks.map((p) => key(p.y, p.rd))).size > 1;
    for (const p of picks) {
      const s = sessions[key(p.y, p.rd)];
      const d = s?.drivers.find((x) => x.c === p.c);
      if (!s || !d || !d.tel) continue;
      out.push({
        id: `${p.y}-${p.rd}-${p.c}`, p, s, d: d as TD, color: COLORS[p.slot],
        short: multi ? `${d.c} ${p.y}` : d.c,
        long: `${d.nm} · ${s.gp.replace(' Grand Prix', '')} ${p.y}`,
      });
    }
    return out;
  });
  const sameCircuit = $derived(laps.length > 0 && laps.every((l) => l.s.c === laps[0].s.c));

  function chan(get: (d: TD) => (number | null)[], scale = 1): Series[] {
    return laps.map((l) => ({
      id: l.id, label: l.long, short: l.short, color: l.color,
      points: get(l.d).map((v, i) => ({ x: i * l.s.step, y: v === null ? null : v * scale })),
    }));
  }
  const speed = $derived(chan((d) => d.tel.v));
  const throttle = $derived(chan((d) => d.tel.thr));
  const brake = $derived(chan((d) => d.tel.brk, 100));
  const gear = $derived(chan((d) => d.tel.g));
  const delta = $derived.by<Series[]>(() => {
    if (laps.length < 2) return [];
    const ref = laps[0].d.tel.t;
    return laps.map((l) => ({
      id: l.id, label: l.long, short: l.short, color: l.color,
      points: l.d.tel.t.map((t, i) => ({
        x: i * l.s.step,
        y: t !== null && ref[i] != null ? (t - (ref[i] as number)) / 1000 : null,
      })),
    }));
  });
  const distFmt = (v: number) => `${f.int(v)} m`;

  // Mapa: quién es más rápido en cada mini-sector
  const N_MINI = 25;
  const map = $derived.by(() => {
    const base = laps[0]?.s ?? session;
    if (!base) return null;
    const xs = base.track.x, ys = base.track.y;
    const pts = xs.map((x, i) => (x !== null && ys[i] !== null ? [x, ys[i] as number] : null));
    const valid = pts.filter((p): p is [number, number] => p !== null);
    if (valid.length < 10) return null;
    const minX = Math.min(...valid.map((p) => p[0])), maxX = Math.max(...valid.map((p) => p[0]));
    const minY = Math.min(...valid.map((p) => p[1])), maxY = Math.max(...valid.map((p) => p[1]));
    const W = 600, pad = 24;
    const sc = (W - 2 * pad) / Math.max(maxX - minX, maxY - minY);
    const H = Math.round((maxY - minY) * sc + 2 * pad);
    const P = (p: [number, number]) => [pad + (p[0] - minX) * sc, H - pad - (p[1] - minY) * sc] as const;
    const line = (a: number, b: number) =>
      pts.slice(a, b + 1).filter((p): p is [number, number] => p !== null).map((p) => P(p).map((v) => v.toFixed(1)).join(',')).join(' ');
    const n = Math.min(pts.length, ...(sameCircuit ? laps.map((l) => l.d.tel.t.length) : [pts.length]));
    const segs: { pts: string; color: string; who: string; gap: number | null }[] = [];
    const wins = new Map<string, number>();
    for (let k = 0; k < N_MINI; k++) {
      const a = Math.floor((k * (n - 1)) / N_MINI), b = Math.floor(((k + 1) * (n - 1)) / N_MINI);
      let best: Lap | null = null, bt = Infinity, second = Infinity;
      if (sameCircuit && laps.length >= 2) {
        for (const l of laps) {
          const ta = l.d.tel.t[a], tb = l.d.tel.t[b];
          if (ta == null || tb == null) continue;
          const dt = tb - ta;
          if (dt < bt) { second = bt; bt = dt; best = l; } else if (dt < second) second = dt;
        }
      }
      if (best) wins.set(best.id, (wins.get(best.id) ?? 0) + 1);
      segs.push({ pts: line(a, b), color: best?.color ?? 'var(--text-muted)', who: best?.short ?? '', gap: best && Number.isFinite(second) ? second - bt : null });
    }
    const corners = base.corners.map((c) => ({ n: c.n, p: P([c.x, c.y]) }));
    const at = cursor !== null ? pts[Math.round(cursor / base.step)] : null;
    return { W, H, segs, corners, wins, at: at ? P(at) : null, start: valid.length ? P(valid[0]) : null };
  });

  const best = $derived(laps.length ? Math.min(...laps.map((l) => l.d.lap.t)) : 0);
  const pctOf = (arr: (number | null)[], pred: (v: number) => boolean) => {
    const v = arr.filter((x): x is number => x !== null);
    return v.length ? (v.filter(pred).length / v.length) * 100 : null;
  };

  // ---------------- Carrera ----------------
  const raceSeries = $derived.by<Series[]>(() => {
    if (!race) return [];
    return rPicks.map((p) => {
      const d = race.drivers.find((x) => x.c === p.c);
      if (!d) return { id: p.c, label: p.c, color: COLORS[p.slot], points: [] };
      const times = d.laps.map((l) => l[0]).filter((t): t is number => !!t);
      const med = median(times) ?? 0;
      const stintAt = (lap: number) => d.st.find((s) => lap >= s.a && lap <= s.b);
      return {
        id: d.c, label: d.nm, short: d.c, color: COLORS[p.slot],
        points: d.laps.map((l, i) => {
          const lap = i + 1;
          const ok = l[0] && (!clean || (l[6] === 0 && i > 0 && l[0] <= med * 1.07));
          const st = stintAt(lap);
          return { x: lap, y: ok ? l[0] : null, label: `Vuelta ${lap} · ${cmpLabel(st?.cmp ?? null)}${l[1] ? `, ${l[1]} vueltas de uso` : ''}` };
        }),
      };
    });
  });
  const totalLaps = $derived(race ? Math.max(...race.drivers.map((d) => d.laps.length)) : 0);
  const traps = $derived(race ? [...race.drivers].filter((d) => d.vmax).sort((a, b) => (b.vmax ?? 0) - (a.vmax ?? 0)) : []);
  const trapMin = $derived(traps.length ? (traps[traps.length - 1].vmax ?? 0) - 5 : 0);
  const trapMax = $derived(traps[0]?.vmax ?? 1);
  const rColor = $derived(new Map(rPicks.map((p) => [p.c, COLORS[p.slot]])));

  // Lluvia según neumáticos usados (el sensor de la pista no es confiable en los primeros años)
  const WET = new Set(['INTERMEDIATE', 'WET']);
  const rWet = $derived.by(() => {
    if (!race) return null;
    let wet = 0, tot = 0;
    for (const d of race.drivers) for (const s of d.st) if (s.cmp && CMP[s.cmp]) { const n = s.b - s.a + 1; tot += n; if (WET.has(s.cmp)) wet += n; }
    return tot ? wet / tot : null;
  });
  const qWet = $derived.by(() => {
    if (!session) return null;
    const c = session.drivers.map((d) => d.lap.cmp).filter((x): x is string => !!x && !!CMP[x]);
    return c.length ? c.filter((x) => WET.has(x)).length / c.length : null;
  });
</script>

{#if error}
  <section class="card"><p class="err" role="alert">{error}</p></section>
{:else}
  <section class="card controls">
    <label>
      <span class="eyebrow">Temporada</span>
      <select value={year} onchange={(e) => setYear(+(e.currentTarget as HTMLSelectElement).value)}>
        {#each years as y (y)}<option value={y}>{y}</option>{/each}
      </select>
    </label>
    <label class="grow">
      <span class="eyebrow">Gran Premio</span>
      <select bind:value={rd}>
        {#each ofYear as r (r.rd)}<option value={r.rd}>R{r.rd} · {r.gp}</option>{/each}
      </select>
    </label>
    <div class="seg" role="group" aria-label="Sesión">
      <button type="button" aria-pressed={mode === 'Q'} disabled={!current?.s.includes('Q')} onclick={() => (mode = 'Q')}>Clasificación</button>
      <button type="button" aria-pressed={mode === 'R'} disabled={!current?.s.includes('R')} onclick={() => (mode = 'R')}>Carrera</button>
    </div>
    {#if mode === 'Q' && session?.env}
      <div class="envrow"><EnvChips env={session.env} wet={qWet} label="Clasificación" /></div>
    {:else if mode === 'R' && race?.env}
      <div class="envrow"><EnvChips env={race.env} wet={rWet} label="Carrera" /></div>
    {/if}
  </section>

  {#if mode === 'Q'}
    <div class:loading>
      <p class="hint">
        Compará las vueltas más rápidas de clasificación, incluso de <b>años distintos</b>: elegí una vuelta en la tabla, cambiá de temporada y agregá otra.
      </p>
      {#if laps.length}
        <ul class="chips" aria-label="Vueltas elegidas">
          {#each laps as l (l.id)}
            <li><span class="dot" style:background={l.color}></span>{l.long} · <b>{f.lap(l.d.lap.t * 1000)}</b>
              <button type="button" aria-label="Quitar {l.long}" onclick={() => (picks = picks.filter((p) => p !== l.p))}>×</button></li>
          {/each}
          <li><button type="button" class="clear" onclick={() => (picks = [])}>Limpiar</button></li>
        </ul>
      {/if}

      {#if laps.length}
        <div class="tel-grid">
          <section class="card span2">
            <header><h3>Velocidad</h3><p>km/h a lo largo de la vuelta</p></header>
            <LineChart series={speed} discrete={false} dots={false} height={300} xFmt={distFmt} yFmt={(v) => `${f.int(v)} km/h`} yTickFmt={(v) => f.int(v)} {cursor} oncursor={(x) => (cursor = x)} noTable />
            {#if delta.length}
              <h4>Diferencia acumulada vs. {laps[0].short}</h4>
              <LineChart series={delta} legend={false} discrete={false} dots={false} height={150} zero compact xFmt={distFmt} yFmt={(v) => `${v > 0 ? '+' : ''}${f.dec2(v)} s`} yTickFmt={(v) => `${f.dec1(v)} s`} {cursor} oncursor={(x) => (cursor = x)} noTable />
              <p class="note">Por encima de cero: pierde tiempo respecto de {laps[0].short}; por debajo: gana.</p>
            {/if}
            <h4>Acelerador</h4>
            <LineChart series={throttle} legend={false} discrete={false} dots={false} height={110} compact yMin={0} yMax={100} xFmt={distFmt} yFmt={(v) => `${f.int(v)} %`} {cursor} oncursor={(x) => (cursor = x)} noTable />
            <h4>Freno</h4>
            <LineChart series={brake} legend={false} discrete={false} dots={false} height={80} compact step yMin={0} yMax={100} xFmt={distFmt} yFmt={(v) => (v > 0 ? 'frenando' : '—')} yTickFmt={(v) => (v === 100 ? 'sí' : v === 0 ? 'no' : '')} {cursor} oncursor={(x) => (cursor = x)} noTable />
            <h4>Marcha</h4>
            <LineChart series={gear} legend={false} discrete={false} dots={false} height={120} step yMin={1} yMax={8} xTitle="distancia" xFmt={distFmt} yFmt={(v) => `${f.int(v)}ª`} {cursor} oncursor={(x) => (cursor = x)} noTable />
          </section>

          {#if map}
            <section class="card">
              <header>
                <h3>{sameCircuit && laps.length >= 2 ? 'Dominio por mini-sector' : 'Trazado'}</h3>
                <p>{laps[0]?.s.gp ?? session?.gp}</p>
              </header>
              <svg viewBox="0 0 {map.W} {map.H}" class="track" role="img" aria-label="Mapa del circuito coloreado según el piloto más rápido en cada mini-sector">
                {#each map.segs as s, i (i)}
                  <polyline points={s.pts} class="under" />
                  <polyline points={s.pts} class="seg-line" style:stroke={s.color}><title>{s.who ? `${s.who} más rápido${s.gap ? ` por ${f.int(s.gap)} ms` : ''}` : ''}</title></polyline>
                {/each}
                {#each map.corners as c (c.n)}
                  <text x={c.p[0]} y={c.p[1]} dy="-9" text-anchor="middle" class="corner">{c.n}</text>
                {/each}
                {#if map.start}<circle cx={map.start[0]} cy={map.start[1]} r="5" class="start" />{/if}
                {#if map.at}<circle cx={map.at[0]} cy={map.at[1]} r="7" class="at" />{/if}
              </svg>
              {#if sameCircuit && laps.length >= 2}
                <ul class="wins">
                  {#each laps as l (l.id)}
                    <li><span class="key" style:background={l.color}></span>{l.short}<b>{map.wins.get(l.id) ?? 0}</b><span class="muted">de {N_MINI}</span></li>
                  {/each}
                </ul>
              {:else if laps.length >= 2}
                <p class="note">Las vueltas son de circuitos distintos: el mapa muestra sólo el primero.</p>
              {/if}
            </section>
          {/if}
        </div>

        <h2 class="section-title">Comparación de vueltas</h2>
        <section class="card">
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Vuelta</th><th class="n">Tiempo</th><th class="n">Dif.</th><th class="n">S1</th><th class="n">S2</th><th class="n">S3</th>
                  <th class="n">Vuelta ideal</th><th class="n">Vel. punta</th><th class="n">Trampa 1</th><th class="n">Trampa 2</th><th class="n">Meta</th>
                  <th class="n">A fondo</th><th class="n">Frenando</th><th>Neumático</th>
                </tr>
              </thead>
              <tbody>
                {#each laps as l (l.id)}
                  {@const ideal = l.d.bs.every((x) => x) ? (l.d.bs as number[]).reduce((a, b) => a + b, 0) : null}
                  <tr>
                    <td><span class="dot" style:background={l.color}></span> {l.long}{#if l.d.lap.qs}<span class="muted"> · {l.d.lap.qs}</span>{/if}{#if l.d.tl}<span class="muted" title="La telemetría de la vuelta más rápida viene incompleta en el origen"> · gráficos de la vuelta {l.d.tl.n} ({f.lap(l.d.tl.t * 1000)})</span>{/if}</td>
                    <td class="n"><b>{f.lap(l.d.lap.t * 1000)}</b></td>
                    <td class="n">{l.d.lap.t === best ? '—' : `+${f.dec2(l.d.lap.t - best).replace(/^0/, '0')} s`}</td>
                    <td class="n">{f.dec2(l.d.lap.s1)}</td>
                    <td class="n">{f.dec2(l.d.lap.s2)}</td>
                    <td class="n">{f.dec2(l.d.lap.s3)}</td>
                    <td class="n">{ideal ? f.lap(ideal * 1000) : '—'}</td>
                    <td class="n">{f.int(Math.max(...l.d.tel.v.filter((v): v is number => v !== null)))} km/h</td>
                    <td class="n">{f.int(l.d.lap.vi1)}</td>
                    <td class="n">{f.int(l.d.lap.vi2)}</td>
                    <td class="n">{f.int(l.d.lap.vfl)}</td>
                    <td class="n">{f.pct(pctOf(l.d.tel.thr, (v) => v >= 98))}</td>
                    <td class="n">{f.pct(pctOf(l.d.tel.brk, (v) => v > 0))}</td>
                    <td><span class="tyre" data-c={l.d.lap.cmp}>{cmpKey(l.d.lap.cmp)}</span> {cmpLabel(l.d.lap.cmp)}{l.d.lap.life ? ` · ${l.d.lap.life} v.` : ''}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
          <p class="note">Vuelta ideal = suma de los mejores sectores del piloto en toda la sesión. “A fondo” = % de la distancia con el acelerador al 98 % o más. Trampas de velocidad en km/h.</p>
        </section>
      {/if}

      {#if session}
        <h2 class="section-title">Clasificación · {session.gp} {session.y}</h2>
        <section class="card">
          <div class="table-wrap">
            <table class="pick">
              <thead><tr><th class="n">#</th><th>Piloto</th><th>Equipo</th><th class="n">Mejor vuelta</th><th class="n">Dif.</th><th class="n">Vel. punta</th><th>Neumático</th><th></th></tr></thead>
              <tbody>
                {#each session.drivers as d, i (d.c)}
                  {@const sel = picks.find((p) => p.y === session.y && p.rd === session.rd && p.c === d.c)}
                  <tr class:on={!!sel} onclick={() => togglePick(d.c)} tabindex="0" onkeydown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), togglePick(d.c))}>
                    <td class="n">{i + 1}</td>
                    <td><span class="dot" style:background={sel ? COLORS[sel.slot] : 'transparent'}></span> {#if d.r}<a href={href(`piloto/${d.r}/`)} onclick={(e) => e.stopPropagation()}>{d.nm}</a>{:else}{d.nm}{/if}</td>
                    <td class="muted">{d.tm ?? '—'}</td>
                    <td class="n">{f.lap(d.lap.t * 1000)}</td>
                    <td class="n">{i === 0 ? '—' : `+${f.dec3(d.lap.t - session.drivers[0].lap.t)}`}</td>
                    <td class="n">{f.int(d.vmax)}</td>
                    <td><span class="tyre" data-c={d.lap.cmp}>{cmpKey(d.lap.cmp)}</span></td>
                    <td class="muted small">{!d.tel ? 'sin telemetría' : sel ? 'quitar' : picks.length < MAX ? 'comparar' : ''}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
          <p class="note">Orden por mejor vuelta de la sesión (no necesariamente la grilla oficial, que aplica penalizaciones y eliminaciones por tanda).</p>
        </section>
      {/if}
    </div>
  {:else if race}
    <div class:loading>
      <h2 class="section-title">Estrategia de neumáticos · {race.gp} {race.y}</h2>
      <section class="card">
        <ul class="legend-cmp">
          {#each ['SOFT', 'MEDIUM', 'HARD', 'INTERMEDIATE', 'WET'] as c (c)}
            <li><span class="tyre" data-c={c}>{cmpKey(c)}</span>{cmpLabel(c)}</li>
          {/each}
          <li class="muted">trama = neumático usado</li>
        </ul>
        <div class="strat" role="table" aria-label="Estrategia de neumáticos por piloto">
          {#each race.drivers as d (d.c)}
            {@const c = rColor.get(d.c)}
            <div class="srow" role="row" class:on={!!c}>
              <button type="button" class="sname" role="rowheader" onclick={() => toggleRace(d.c)} aria-pressed={!!c}>
                <span class="dot" style:background={c ?? 'transparent'}></span>{d.pos ?? '—'}. {d.c}
              </button>
              <div class="bars" role="cell">
                {#each d.st as s, i (i)}
                  <span
                    class="stint"
                    class:used={!s.new}
                    data-c={s.cmp}
                    style:left="{((s.a - 1) / totalLaps) * 100}%"
                    style:width="calc({((s.b - s.a + 1) / totalLaps) * 100}% - 2px)"
                    title="{d.nm}: {cmpLabel(s.cmp)} {s.new ? 'nuevo' : 'usado'}, vueltas {s.a}–{s.b} ({s.b - s.a + 1})"
                  >{s.b - s.a >= 4 ? cmpKey(s.cmp) : ''}</span>
                {/each}
              </div>
            </div>
          {/each}
          <div class="srow axis" aria-hidden="true">
            <span></span>
            <div class="bars">
              {#each [1, Math.round(totalLaps / 4), Math.round(totalLaps / 2), Math.round((3 * totalLaps) / 4), totalLaps] as t (t)}
                <span class="tick" style:left="{((t - 0.5) / totalLaps) * 100}%">{t}</span>
              {/each}
            </div>
          </div>
        </div>
        <p class="note">Tocá un piloto para sumarlo al gráfico de ritmo.</p>
      </section>

      <div class="grid grid-2">
        <section class="card">
          <header>
            <h3>Ritmo vuelta a vuelta</h3>
            <label class="tog"><input type="checkbox" bind:checked={clean} /> sin boxes ni safety car</label>
          </header>
          <LineChart series={raceSeries} dots={false} xTitle="vuelta" yTitle="Tiempo de vuelta" yFmt={(v) => f.lap(v * 1000)} yTickFmt={(v) => f.lap(v * 1000).replace(/,\d+$/, '')} />
        </section>
        <section class="card">
          <header><h3>Velocidad punta en carrera</h3><p>máximo en la trampa de velocidad</p></header>
          <ol class="traps">
            {#each traps as d (d.c)}
              <li>
                <span class="tn"><span class="dot" style:background={rColor.get(d.c) ?? 'transparent'}></span>{d.c}</span>
                <span class="tb"><span style:width="{(((d.vmax ?? 0) - trapMin) / (trapMax - trapMin)) * 100}%"></span></span>
                <b class="num">{f.int(d.vmax)} km/h</b>
              </li>
            {/each}
          </ol>
          <p class="note">La escala arranca en {f.int(trapMin)} km/h para que se vean las diferencias.</p>
        </section>
      </div>
    </div>
  {:else}
    <p class="muted">Cargando…</p>
  {/if}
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
    flex-basis: 100%;
  }
  .envrow :global(.env) {
    margin-top: 0;
  }
  .seg button:disabled {
    opacity: 0.4;
    cursor: not-allowed;
  }
  .err {
    color: var(--accent);
  }
  .hint {
    margin: 1rem 0 0.6rem;
    color: var(--text-muted);
    font-size: 0.88rem;
  }
  .chips {
    list-style: none;
    padding: 0;
    margin: 0 0 1rem;
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }
  .chips li {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    background: var(--surface-2);
    border: 1px solid var(--line);
    border-radius: 999px;
    padding: 0.25rem 0.35rem 0.25rem 0.7rem;
    font-size: 0.85rem;
  }
  .chips button {
    border: 0;
    background: var(--surface-3);
    color: var(--text-secondary);
    border-radius: 999px;
    min-width: 22px;
    height: 22px;
    cursor: pointer;
    font: inherit;
  }
  .chips .clear {
    padding: 0 0.6rem;
  }
  .dot {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
    flex: none;
  }
  .key {
    display: inline-block;
    width: 14px;
    height: 3px;
    border-radius: 2px;
  }
  .tel-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.7fr) minmax(280px, 1fr);
    gap: 1rem;
    align-items: start;
  }
  @media (max-width: 980px) {
    .tel-grid {
      grid-template-columns: 1fr;
    }
  }
  h4 {
    margin: 1rem 0 0.25rem;
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-muted);
  }
  .track {
    width: 100%;
    height: auto;
    display: block;
  }
  .track .under {
    fill: none;
    stroke: var(--surface-3);
    stroke-width: 12;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .track .seg-line {
    fill: none;
    stroke-width: 6;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .track .corner {
    font-size: 11px;
    fill: var(--text-muted);
    font-weight: 600;
  }
  .track .start {
    fill: var(--text-primary);
    stroke: var(--surface-1);
    stroke-width: 2;
  }
  .track .at {
    fill: none;
    stroke: var(--text-primary);
    stroke-width: 2.5;
  }
  .wins {
    list-style: none;
    padding: 0;
    margin: 0.8rem 0 0;
    display: grid;
    gap: 0.35rem;
    font-size: 0.88rem;
  }
  .wins li {
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }
  .wins b {
    margin-left: auto;
    font-variant-numeric: tabular-nums;
  }
  .tyre {
    display: inline-grid;
    place-items: center;
    min-width: 20px;
    height: 20px;
    padding: 0 3px;
    border-radius: 50%;
    font-size: 0.66rem;
    font-weight: 800;
    color: #111;
    background: var(--cmp, #888);
    vertical-align: middle;
  }
  [data-c='SOFT'],
  [data-c='SUPERSOFT'],
  [data-c='ULTRASOFT'],
  [data-c='HYPERSOFT'] {
    --cmp: #e8343e;
  }
  [data-c='MEDIUM'] {
    --cmp: #f2c230;
  }
  [data-c='HARD'],
  [data-c='SUPERHARD'] {
    --cmp: #e9e8e4;
  }
  [data-c='INTERMEDIATE'] {
    --cmp: #3fae49;
  }
  [data-c='WET'] {
    --cmp: #2d7fd0;
  }
  :global(:root[data-theme='light']) [data-c='HARD'] {
    --cmp: #d6d5cf;
  }
  .pick tbody tr {
    cursor: pointer;
  }
  .pick tr.on td {
    background: color-mix(in oklab, var(--text-primary) 5%, transparent);
    font-weight: 600;
  }
  .pick a {
    text-decoration: none;
  }
  .small {
    font-size: 0.78rem;
  }
  .note {
    margin-top: 0.6rem;
  }
  .legend-cmp {
    list-style: none;
    padding: 0;
    margin: 0 0 1rem;
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem 1rem;
    font-size: 0.82rem;
    color: var(--text-secondary);
  }
  .legend-cmp li {
    display: flex;
    align-items: center;
    gap: 0.35rem;
  }
  .strat {
    display: grid;
    gap: 4px;
  }
  .srow {
    display: grid;
    grid-template-columns: 86px 1fr;
    align-items: center;
    gap: 0.5rem;
  }
  .sname {
    border: 0;
    background: none;
    color: var(--text-secondary);
    font: inherit;
    font-size: 0.8rem;
    font-weight: 600;
    text-align: left;
    display: flex;
    gap: 0.35rem;
    align-items: center;
    cursor: pointer;
    padding: 0;
    font-variant-numeric: tabular-nums;
  }
  .srow.on .sname {
    color: var(--text-primary);
  }
  .bars {
    position: relative;
    height: 18px;
  }
  .stint {
    position: absolute;
    top: 0;
    bottom: 0;
    border-radius: 4px;
    background: var(--cmp, #888);
    color: #111;
    font-size: 0.64rem;
    font-weight: 800;
    display: grid;
    place-items: center;
    overflow: hidden;
  }
  .stint.used {
    background-image: repeating-linear-gradient(135deg, rgb(0 0 0 / 0.22) 0 3px, transparent 3px 7px);
  }
  .axis .bars {
    height: 16px;
  }
  .tick {
    position: absolute;
    transform: translateX(-50%);
    font-size: 0.7rem;
    color: var(--text-muted);
    font-variant-numeric: tabular-nums;
  }
  .tog {
    font-size: 0.82rem;
    color: var(--text-secondary);
    display: flex;
    gap: 0.35rem;
    align-items: center;
  }
  .traps {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 3px;
  }
  .traps li {
    display: grid;
    grid-template-columns: 60px 1fr 78px;
    gap: 0.6rem;
    align-items: center;
    font-size: 0.82rem;
  }
  .tn {
    display: flex;
    gap: 0.35rem;
    align-items: center;
    font-weight: 600;
  }
  .tb span {
    display: block;
    height: 10px;
    border-radius: 0 4px 4px 0;
    background: var(--s1);
  }
  .traps b {
    text-align: right;
  }
</style>
