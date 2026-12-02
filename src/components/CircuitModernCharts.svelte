<script lang="ts">
  // Gráficos por año de la era moderna para la ficha de un circuito
  import LineChart, { type Series } from './LineChart.svelte';
  import type { CircuitYear } from '../lib/data';
  import * as f from '../lib/format';

  let { years }: { years: CircuitYear[] } = $props();

  const pt = (k: keyof CircuitYear) => years.map((y) => ({ x: y.y, y: (y[k] as number | null | undefined) ?? null }));
  const speed: Series[] = [
    { id: 'vmax', label: 'Velocidad punta (clasificación)', short: 'Punta', color: 'var(--s1)', points: pt('vmaxQ') },
    { id: 'pole', label: 'Velocidad media de la vuelta de pole', short: 'Media pole', color: 'var(--s2)', points: pt('poleSpeed') },
  ];
  const temp: Series[] = [
    { id: 'track', label: 'Pista (media)', short: 'Pista', color: 'var(--s2)', points: pt('track') },
    { id: 'air', label: 'Aire (media)', short: 'Aire', color: 'var(--s1)', points: pt('air') },
  ];
</script>

<div class="grid grid-2">
  <section class="card">
    <header><h3>Velocidad por año</h3><p>km/h</p></header>
    <LineChart series={speed} xTitle="año" yFmt={(v) => `${f.int(v)} km/h`} yTickFmt={(v) => f.int(v)} height={260} />
  </section>
  <section class="card">
    <header><h3>Temperatura en carrera</h3><p>°C</p></header>
    <LineChart series={temp} xTitle="año" yFmt={(v) => `${f.dec1(v)} °C`} yTickFmt={(v) => `${f.int(v)}°`} height={260} />
  </section>
</div>
