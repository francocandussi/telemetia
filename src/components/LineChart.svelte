<script lang="ts">
  export type Pt = { x: number; y: number | null; label?: string };
  export type Series = {
    id: string;
    label: string;
    short?: string;
    color: string;
    points: Pt[];
    /** serie de contexto: gris, sin etiqueta ni tooltip */
    muted?: boolean;
  };

  interface Props {
    series: Series[];
    height?: number;
    /** invierte Y (posición 1 arriba / menor es mejor arriba) */
    invert?: boolean;
    /** incluye y dibuja la línea de cero */
    zero?: boolean;
    xFmt?: (v: number) => string;
    yFmt?: (v: number) => string;
    yTickFmt?: (v: number) => string;
    xTitle?: string;
    yTitle?: string;
    dots?: 'auto' | boolean;
    yMin?: number;
    yMax?: number;
    /** paso discreto en X (años, vueltas): el crosshair salta entre valores exactos */
    discrete?: boolean;
    step?: boolean;
    empty?: string;
    /** cursor compartido entre gráficos (valor X) */
    cursor?: number | null;
    oncursor?: (x: number | null) => void;
    /** oculta el botón de tabla (p. ej. series muy densas) */
    noTable?: boolean;
    compact?: boolean;
    legend?: boolean;
  }

  let {
    series,
    height = 300,
    invert = false,
    zero = false,
    xFmt = (v: number) => String(Math.round(v)),
    yFmt = (v: number) => String(v),
    yTickFmt,
    xTitle = '',
    yTitle = '',
    dots = 'auto',
    yMin,
    yMax,
    discrete = true,
    step = false,
    empty = 'Sin datos para esta selección.',
    cursor,
    oncursor,
    noTable = false,
    compact = false,
    legend = true,
  }: Props = $props();

  let width = $state(640);
  let localHover = $state<number | null>(null);
  const hover = $derived(cursor !== undefined ? cursor : localHover);
  function setHover(x: number | null) {
    localHover = x;
    oncursor?.(x);
  }
  let showTable = $state(false);
  let svgEl: SVGSVGElement | undefined = $state();

  const M = $derived({ t: compact ? 6 : 12, r: width < 520 ? 16 : 104, b: compact ? 8 : xTitle ? 44 : 30, l: 54 });
  const iw = $derived(Math.max(10, width - M.l - M.r));
  const ih = $derived(height - M.t - M.b);

  const active = $derived(series.filter((s) => !s.muted && s.points.some((p) => p.y !== null)));
  const valid = $derived(series.flatMap((s) => s.points.filter((p) => p.y !== null && Number.isFinite(p.y))));

  function niceStep(span: number, count: number) {
    const raw = span / Math.max(1, count);
    const mag = 10 ** Math.floor(Math.log10(raw));
    const n = raw / mag;
    return (n >= 7.5 ? 10 : n >= 3.5 ? 5 : n >= 1.5 ? 2 : 1) * mag;
  }
  function ticks(a: number, b: number, count: number) {
    if (a === b) return [a];
    const st = niceStep(b - a, count);
    const out: number[] = [];
    for (let v = Math.ceil(a / st) * st; v <= b + st * 1e-9; v += st) out.push(+v.toFixed(10));
    return out;
  }

  const xDom = $derived.by(() => {
    if (!valid.length) return [0, 1] as [number, number];
    let a = Infinity, b = -Infinity;
    for (const p of valid) { if (p.x < a) a = p.x; if (p.x > b) b = p.x; }
    return (a === b ? [a - 1, b + 1] : [a, b]) as [number, number];
  });
  const yDom = $derived.by(() => {
    if (!valid.length) return [0, 1] as [number, number];
    let a = Infinity, b = -Infinity;
    for (const p of valid) { const y = p.y as number; if (y < a) a = y; if (y > b) b = y; }
    if (zero) { a = Math.min(a, 0); b = Math.max(b, 0); }
    if (yMin !== undefined) a = yMin;
    if (yMax !== undefined) b = yMax;
    if (a === b) { a -= 1; b += 1; }
    const pad = (b - a) * 0.06;
    return [yMin !== undefined ? a : a - pad, yMax !== undefined ? b : b + pad] as [number, number];
  });

  const sx = (v: number) => M.l + ((v - xDom[0]) / (xDom[1] - xDom[0])) * iw;
  const sy = (v: number) =>
    invert ? M.t + ((v - yDom[0]) / (yDom[1] - yDom[0])) * ih : M.t + ((yDom[1] - v) / (yDom[1] - yDom[0])) * ih;

  const xTicks = $derived(ticks(xDom[0], xDom[1], Math.max(2, Math.floor(iw / 90))).filter((t) => !discrete || Number.isInteger(t)));
  const yTicks = $derived(ticks(yDom[0], yDom[1], Math.max(2, Math.floor(ih / 48))));

  function pathOf(pts: Pt[]) {
    let d = '';
    let pen = false;
    let prev: Pt | null = null;
    for (const p of pts) {
      if (p.y === null || !Number.isFinite(p.y)) { pen = false; prev = null; continue; }
      const X = sx(p.x).toFixed(1), Y = sy(p.y).toFixed(1);
      if (!pen) d += `M${X},${Y}`;
      else if (step && prev) d += `H${X}V${Y}`;
      else d += `L${X},${Y}`;
      pen = true;
      prev = p;
    }
    return d;
  }

  const showDots = $derived(dots === true || (dots === 'auto' && active.every((s) => s.points.length <= 40)));

  // Etiquetas directas en el extremo derecho, sin solaparse
  const endLabels = $derived.by(() => {
    if (width < 520 || active.length > 4) return [];
    const ls = active
      .map((s) => {
        const last = [...s.points].reverse().find((p) => p.y !== null);
        return last ? { s, y: sy(last.y as number), x: sx(last.x) } : null;
      })
      .filter((v): v is { s: Series; y: number; x: number } => v !== null)
      .sort((a, b) => a.y - b.y);
    const gap = 15;
    for (let i = 1; i < ls.length; i++) if (ls[i].y - ls[i - 1].y < gap) ls[i].y = ls[i - 1].y + gap;
    const over = ls.length ? ls[ls.length - 1].y - (M.t + ih) : 0;
    if (over > 0) for (const l of ls) l.y -= over;
    return ls;
  });

  // Valores X únicos para el crosshair
  const xs = $derived([...new Set(active.flatMap((s) => s.points.filter((p) => p.y !== null).map((p) => p.x)))].sort((a, b) => a - b));

  function nearest(pts: Pt[], x: number): Pt | null {
    let best: Pt | null = null;
    let bd = Infinity;
    let lo = 0, hi = pts.length - 1;
    if (pts.length > 64) {
      while (hi - lo > 8) { const m = (lo + hi) >> 1; if (pts[m].x < x) lo = m; else hi = m; }
      lo = Math.max(0, lo - 8); hi = Math.min(pts.length - 1, hi + 8);
    }
    for (let k = lo; k <= hi; k++) {
      const p = pts[k];
      if (p.y === null) continue;
      const d = Math.abs(p.x - x);
      if (d < bd) { bd = d; best = p; }
    }
    const tol = discrete ? 0.5 : (xDom[1] - xDom[0]) * 0.03;
    if (pts.length > 200) return best;
    return best && bd <= tol ? best : null;
  }

  function snap(x: number) {
    if (!xs.length) return null;
    let lo = 0, hi = xs.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (xs[m] < x) lo = m; else hi = m; }
    return Math.abs(xs[lo] - x) <= Math.abs(xs[hi] - x) ? xs[lo] : xs[hi];
  }

  function onMove(e: PointerEvent) {
    if (!svgEl) return;
    const rect = svgEl.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * width;
    const x = xDom[0] + ((px - M.l) / iw) * (xDom[1] - xDom[0]);
    const v = discrete ? snap(Math.max(xDom[0], Math.min(xDom[1], x))) : Math.max(xDom[0], Math.min(xDom[1], x));
    setHover(v);
  }

  function onKey(e: KeyboardEvent) {
    if (!xs.length) return;
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight' && e.key !== 'Escape') return;
    e.preventDefault();
    if (e.key === 'Escape') { setHover(null); return; }
    const cur = hover === null ? null : snap(hover);
    const i = cur === null ? (e.key === 'ArrowRight' ? -1 : xs.length) : xs.indexOf(cur);
    const stepN = discrete ? 1 : Math.max(1, Math.round(xs.length / 100));
    setHover(xs[Math.max(0, Math.min(xs.length - 1, i + (e.key === 'ArrowRight' ? stepN : -stepN)))]);
  }

  const tip = $derived.by(() => {
    if (hover === null) return null;
    const rows = active
      .map((s) => ({ s, p: nearest(s.points, hover as number) }))
      .filter((r) => r.p !== null) as { s: Series; p: Pt }[];
    if (!rows.length) return null;
    const title = rows[0].p.label ?? xFmt(hover);
    const left = sx(hover);
    return { rows, title, left, flip: left > width * 0.62 };
  });

  const yt = $derived(yTickFmt ?? yFmt);
  const tableRows = $derived(
    xs.map((x) => ({ x, cells: active.map((s) => nearest(s.points, x)) }))
  );
</script>

<div class="chart" bind:clientWidth={width}>
  {#if legend && active.length >= 2}
    <ul class="legend" aria-label="Series">
      {#each active as s (s.id)}
        <li><span class="key" style:background={s.color}></span>{s.label}</li>
      {/each}
    </ul>
  {/if}
  {#if yTitle}<p class="ytitle">{yTitle}</p>{/if}

  {#if !valid.length}
    <div class="empty" style:height="{height}px">{empty}</div>
  {:else}
    <div class="plot">
      <svg
        bind:this={svgEl}
        viewBox="0 0 {width} {height}"
        width="100%"
        height={height}
        role="img"
        aria-label={yTitle || 'Gráfico de líneas'}
        tabindex="0"
        onpointermove={onMove}
        onpointerleave={() => setHover(null)}
        onkeydown={onKey}
      >
        <g class="grid">
          {#each yTicks as t (t)}
            <line x1={M.l} x2={M.l + iw} y1={sy(t)} y2={sy(t)} />
            <text x={M.l - 8} y={sy(t)} dy="0.32em" text-anchor="end">{yt(t)}</text>
          {/each}
          {#if !compact}
            {#each xTicks as t (t)}
              <text x={sx(t)} y={M.t + ih + 20} text-anchor="middle">{xFmt(t)}</text>
            {/each}
          {/if}
          {#if zero && yDom[0] < 0 && yDom[1] > 0}
            <line class="zero" x1={M.l} x2={M.l + iw} y1={sy(0)} y2={sy(0)} />
          {/if}
        </g>

        {#each series.filter((s) => s.muted) as s (s.id)}
          <path d={pathOf(s.points)} class="line muted" />
        {/each}
        {#each active as s (s.id)}
          <path d={pathOf(s.points)} class="line" style:stroke={s.color} />
        {/each}
        {#if showDots}
          {#each active as s (s.id)}
            {#each s.points as p, i (i)}
              {#if p.y !== null}
                <circle cx={sx(p.x)} cy={sy(p.y)} r="4" style:fill={s.color} class="pt" />
              {/if}
            {/each}
          {/each}
        {/if}

        {#each endLabels as l (l.s.id)}
          <g class="endlabel">
            <line x1={M.l + iw + 6} x2={M.l + iw + 18} y1={l.y} y2={l.y} style:stroke={l.s.color} />
            <text x={M.l + iw + 22} y={l.y} dy="0.32em">{l.s.short ?? l.s.label}</text>
          </g>
        {/each}

        {#if tip}
          <line class="cross" x1={tip.left} x2={tip.left} y1={M.t} y2={M.t + ih} />
          {#each tip.rows as r (r.s.id)}
            <circle cx={sx(r.p.x)} cy={sy(r.p.y as number)} r="5" style:fill={r.s.color} class="pt hot" />
          {/each}
        {/if}
        {#if xTitle}
          <text class="xtitle" x={M.l + iw} y={height - 2} text-anchor="end">{xTitle}</text>
        {/if}
      </svg>

      {#if tip}
        <div class="tip" class:flip={tip.flip} style:left="{(tip.left / width) * 100}%" role="status">
          <p class="tt">{tip.title}</p>
          {#each tip.rows as r (r.s.id)}
            <p class="row">
              <span class="key" style:background={r.s.color}></span>
              <b>{yFmt(r.p.y as number)}</b>
              <span>{r.s.short ?? r.s.label}</span>
            </p>
          {/each}
        </div>
      {/if}
    </div>

    {#if !noTable}
    <button class="tbtn" type="button" aria-expanded={showTable} onclick={() => (showTable = !showTable)}>
      {showTable ? 'Ocultar tabla' : 'Ver tabla'}
    </button>
    {#if showTable}
      <div class="table-wrap tbl">
        <table>
          <thead>
            <tr>
              <th>{xTitle || 'X'}</th>
              {#each active as s (s.id)}<th class="n">{s.short ?? s.label}</th>{/each}
            </tr>
          </thead>
          <tbody>
            {#each tableRows as row (row.x)}
              <tr>
                <td>{row.cells.find((c) => c)?.label ?? xFmt(row.x)}</td>
                {#each row.cells as c, i (i)}<td class="n">{c && c.y !== null ? yFmt(c.y) : '—'}</td>{/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
    {/if}
  {/if}
</div>

<style>
  .chart {
    position: relative;
    width: 100%;
  }
  .legend {
    list-style: none;
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem 1rem;
    margin: 0 0 0.5rem;
    padding: 0;
    font-size: 0.82rem;
    color: var(--text-secondary);
  }
  .legend li {
    display: flex;
    align-items: center;
    gap: 0.4rem;
  }
  .key {
    display: inline-block;
    width: 14px;
    height: 3px;
    border-radius: 2px;
    flex: none;
  }
  .ytitle {
    font-size: 0.75rem;
    color: var(--text-muted);
    margin-bottom: 0.15rem;
  }
  .plot {
    position: relative;
  }
  svg {
    display: block;
    overflow: visible;
    touch-action: pan-y;
    outline-offset: 4px;
    border-radius: 6px;
  }
  .grid line {
    stroke: var(--grid);
    stroke-width: 1;
  }
  .grid line.zero {
    stroke: var(--text-muted);
    stroke-dasharray: 3 3;
  }
  .grid text,
  .xtitle {
    fill: var(--text-muted);
    font-size: 11px;
    font-variant-numeric: tabular-nums;
  }
  .line {
    fill: none;
    stroke-width: 2;
    stroke-linejoin: round;
    stroke-linecap: round;
  }
  .line.muted {
    stroke: var(--muted-series);
    stroke-width: 1.25;
  }
  .pt {
    stroke: var(--surface-1);
    stroke-width: 2;
  }
  .pt.hot {
    stroke-width: 2.5;
  }
  .cross {
    stroke: var(--text-muted);
    stroke-width: 1;
    pointer-events: none;
  }
  .endlabel line {
    stroke-width: 3;
    stroke-linecap: round;
  }
  .endlabel text {
    fill: var(--text-secondary);
    font-size: 12px;
    font-weight: 600;
  }
  .tip {
    position: absolute;
    top: 6px;
    transform: translateX(14px);
    pointer-events: none;
    background: var(--surface-3);
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 0.5rem 0.7rem;
    font-size: 0.8rem;
    min-width: 150px;
    box-shadow: 0 10px 30px -10px rgb(0 0 0 / 0.5);
    z-index: 5;
  }
  .tip.flip {
    transform: translateX(calc(-100% - 14px));
  }
  .tt {
    color: var(--text-muted);
    font-size: 0.72rem;
    margin-bottom: 0.25rem;
    font-weight: 600;
  }
  .row {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    white-space: nowrap;
  }
  .row b {
    font-variant-numeric: tabular-nums;
    color: var(--text-primary);
  }
  .row span:last-child {
    color: var(--text-secondary);
  }
  .empty {
    display: grid;
    place-items: center;
    color: var(--text-muted);
    font-size: 0.9rem;
    border: 1px dashed var(--line);
    border-radius: var(--radius-sm);
  }
  .tbtn {
    margin-top: 0.4rem;
    border: 0;
    background: none;
    color: var(--text-muted);
    font: inherit;
    font-size: 0.78rem;
    cursor: pointer;
    padding: 0.2rem 0;
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  .tbl {
    max-height: 320px;
    overflow: auto;
    margin-top: 0.5rem;
  }
</style>
