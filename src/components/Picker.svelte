<script lang="ts">
  import { norm } from '../lib/data';

  export type Item = { id: string; label: string; sub?: string; search?: string; badge?: string };
  interface Props {
    items: Item[];
    selected: { id: string; label: string; color: string }[];
    max?: number;
    placeholder?: string;
    onadd: (id: string) => void;
    onremove: (id: string) => void;
  }
  let { items, selected, max = 4, placeholder = 'Buscar…', onadd, onremove }: Props = $props();

  let q = $state('');
  let open = $state(false);
  let idx = $state(0);
  const uid = Math.random().toString(36).slice(2, 8);

  const index = $derived(items.map((it) => ({ it, key: norm(`${it.label} ${it.search ?? ''} ${it.sub ?? ''}`) })));
  const results = $derived.by(() => {
    const taken = new Set(selected.map((s) => s.id));
    const terms = norm(q.trim()).split(/\s+/).filter(Boolean);
    const out: Item[] = [];
    for (const { it, key } of index) {
      if (taken.has(it.id)) continue;
      if (terms.every((t) => key.includes(t))) out.push(it);
      if (out.length >= 8) break;
    }
    return out;
  });
  const full = $derived(selected.length >= max);

  function pick(id: string) {
    onadd(id);
    q = '';
    idx = 0;
  }
  function onKey(e: KeyboardEvent) {
    if (e.key === 'ArrowDown') { e.preventDefault(); open = true; idx = Math.min(results.length - 1, idx + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); idx = Math.max(0, idx - 1); }
    else if (e.key === 'Enter' && results[idx]) { e.preventDefault(); pick(results[idx].id); }
    else if (e.key === 'Escape') { open = false; }
    else if (e.key === 'Backspace' && !q && selected.length) onremove(selected[selected.length - 1].id);
  }
</script>

<div class="picker">
  <ul class="chips" aria-label="Selección">
    {#each selected as s (s.id)}
      <li class="chip fade-in">
        <span class="dot" style:background={s.color}></span>
        <span>{s.label}</span>
        <button type="button" aria-label="Quitar {s.label}" onclick={() => onremove(s.id)}>×</button>
      </li>
    {/each}
  </ul>
  <div class="box">
    <input
      type="search"
      role="combobox"
      aria-expanded={open && results.length > 0}
      aria-controls="lb-{uid}"
      aria-activedescendant={open && results[idx] ? `op-${uid}-${idx}` : undefined}
      autocomplete="off"
      placeholder={full ? `Máximo ${max} — quitá uno para agregar` : placeholder}
      disabled={full}
      bind:value={q}
      onfocus={() => (open = true)}
      onblur={() => setTimeout(() => (open = false), 120)}
      oninput={() => { open = true; idx = 0; }}
      onkeydown={onKey}
    />
    {#if open && results.length && !full}
      <ul class="list" role="listbox" id="lb-{uid}">
        {#each results as r, i (r.id)}
          <li
            id="op-{uid}-{i}"
            role="option"
            aria-selected={i === idx}
            class:on={i === idx}
            onpointerdown={(e) => { e.preventDefault(); pick(r.id); }}
            onpointerenter={() => (idx = i)}
          >
            <span class="lbl">{r.label}</span>
            {#if r.sub}<span class="sub">{r.sub}</span>{/if}
            {#if r.badge}<span class="badge">{r.badge}</span>{/if}
          </li>
        {/each}
      </ul>
    {/if}
  </div>
</div>

<style>
  .picker {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
  }
  .chips {
    display: contents;
    list-style: none;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    padding: 0.35rem 0.4rem 0.35rem 0.75rem;
    background: var(--surface-2);
    border: 1px solid var(--line);
    border-radius: 999px;
    font-weight: 600;
    font-size: 0.9rem;
  }
  .dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
  }
  .chip button {
    border: 0;
    background: var(--surface-3);
    color: var(--text-secondary);
    width: 22px;
    height: 22px;
    border-radius: 50%;
    cursor: pointer;
    font-size: 1rem;
    line-height: 1;
  }
  .chip button:hover {
    color: var(--text-primary);
  }
  .box {
    position: relative;
    flex: 1 1 240px;
  }
  input {
    width: 100%;
    border-radius: 999px !important;
    padding-inline: 1rem !important;
  }
  .list {
    position: absolute;
    z-index: 30;
    top: calc(100% + 6px);
    left: 0;
    right: 0;
    list-style: none;
    margin: 0;
    padding: 0.35rem;
    background: var(--surface-1);
    border: 1px solid var(--line);
    border-radius: 12px;
    box-shadow: 0 20px 40px -16px rgb(0 0 0 / 0.6);
    max-height: 340px;
    overflow: auto;
  }
  .list li {
    display: flex;
    align-items: baseline;
    gap: 0.6rem;
    padding: 0.5rem 0.65rem;
    border-radius: 8px;
    cursor: pointer;
  }
  .list li.on {
    background: var(--surface-2);
  }
  .lbl {
    font-weight: 600;
  }
  .sub {
    color: var(--text-muted);
    font-size: 0.82rem;
  }
  .badge {
    margin-left: auto;
    font-size: 0.72rem;
    color: var(--text-secondary);
    font-variant-numeric: tabular-nums;
  }
</style>
