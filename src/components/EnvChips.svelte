<script lang="ts">
  import type { Env } from '../lib/data';
  import * as f from '../lib/format';

  /** wet: fracción de vueltas con neumáticos de lluvia (más confiable que el sensor de la pista) */
  let { env, label = 'Condiciones', wet: wetShare }: { env?: Env | null; label?: string; wet?: number | null } = $props();
  const rain = $derived(wetShare !== undefined ? wetShare : (env?.rain ?? null));
  const wet = $derived((rain ?? 0) >= 0.1);
</script>

{#if env}
  <ul class="env" aria-label={label}>
    <li class="lbl">{label}</li>
    {#if env.air != null}<li><span aria-hidden="true">🌡</span> Aire <b>{f.dec1(env.air)} °C</b></li>{/if}
    {#if env.track != null}<li>Pista <b>{f.dec1(env.track)} °C</b>{#if env.trackMax != null}<span class="muted"> (máx. {f.dec1(env.trackMax)})</span>{/if}</li>{/if}
    {#if env.hum != null}<li><span aria-hidden="true">💧</span> Humedad <b>{f.int(env.hum)} %</b></li>{/if}
    {#if rain != null}
      <li class:hl={wet}><span aria-hidden="true">{wet ? '🌧' : '☀️'}</span> {#if wet}Con lluvia: <b>{f.int(rain * 100)} %</b> de las vueltas con neumáticos de lluvia{:else}<b>Seco</b>{/if}</li>
    {/if}
    {#if env.sc != null}
      <li class:hl={(env.sc ?? 0) > 0}>Safety Car <b>×{env.sc}</b>{#if env.scLaps?.length}<span class="muted"> (vuelta {env.scLaps.join(', ')})</span>{/if}</li>
    {/if}
    {#if env.vsc != null}<li class:hl={(env.vsc ?? 0) > 0}>VSC <b>×{env.vsc}</b></li>{/if}
    {#if env.red != null}<li class:hl={(env.red ?? 0) > 0}><span aria-hidden="true">🟥</span> Bandera roja <b>×{env.red}</b></li>{/if}
  </ul>
{/if}

<style>
  .env {
    list-style: none;
    margin: 0.9rem 0 0;
    padding: 0;
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
    font-size: 0.82rem;
    color: var(--text-secondary);
  }
  .env li {
    background: var(--surface-2);
    border: 1px solid var(--line);
    border-radius: 999px;
    padding: 0.25rem 0.7rem;
    white-space: nowrap;
  }
  .env li.lbl {
    background: none;
    border: 0;
    padding-left: 0;
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    font-weight: 700;
    color: var(--text-muted);
    align-self: center;
  }
  .env li.hl {
    border-color: color-mix(in oklab, var(--text-primary) 35%, var(--line));
    color: var(--text-primary);
  }
  b {
    color: var(--text-primary);
    font-variant-numeric: tabular-nums;
  }
</style>
