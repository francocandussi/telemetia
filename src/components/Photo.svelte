<script lang="ts">
  import type { Img } from '../lib/data';

  interface Props {
    img?: Img | null;
    name: string;
    /** 'd' = retrato de piloto, 'c' = mapa de circuito */
    kind?: 'd' | 'c';
    size?: 'sm' | 'md' | 'lg';
    /** muestra el crédito como pie de foto (si no, queda en un ícono con tooltip) */
    caption?: boolean;
    eager?: boolean;
  }
  let { img, name, kind = 'd', size = 'md', caption = false, eager = false }: Props = $props();

  let failed = $state(false);
  const initials = $derived(
    name
      .split(/\s+/)
      .filter(Boolean)
      .map((w) => w[0])
      .slice(0, 2)
      .join('')
      .toUpperCase(),
  );
  const credit = $derived(img ? `${img.author ? `${img.author} · ` : ''}${img.license}` : '');
</script>

<figure class="ph {kind} {size}" class:noimg={!img || failed}>
  <div class="frame">
    {#if img && !failed}
      <img
        src={img.src}
        width={img.w}
        height={img.h}
        alt={kind === 'd' ? `Foto de ${name}` : `Trazado de ${name}`}
        loading={eager ? 'eager' : 'lazy'}
        decoding="async"
        referrerpolicy="no-referrer"
        onerror={() => (failed = true)}
      />
    {:else if kind === 'd'}
      <span class="ini" aria-hidden="true">{initials}</span>
    {:else}
      <svg viewBox="0 0 24 24" aria-hidden="true" class="ico"><path d="M4 16c0-5 3-9 8-9s6 2 6 4-2 3-4 3-3 1-3 3 1 3 4 3H7c-2 0-3-1-3-4Z" fill="none" stroke="currentColor" stroke-width="1.5" /></svg>
    {/if}
  </div>
  {#if img && !failed}
    {#if caption}
      <figcaption>
        <a href={img.page} rel="noopener" target="_blank">{kind === 'd' ? 'Foto' : 'Imagen'}: {credit}</a>
      </figcaption>
    {:else}
      <a class="cr" href={img.page} rel="noopener" target="_blank" title="Imagen: {credit} (Wikimedia Commons)" aria-label="Créditos de la imagen: {credit}">i</a>
    {/if}
  {/if}
</figure>

<style>
  .ph {
    margin: 0;
    position: relative;
    flex: none;
  }
  .frame {
    overflow: hidden;
    display: grid;
    place-items: center;
    background: var(--surface-3);
    color: var(--text-muted);
  }
  img {
    display: block;
    width: 100%;
    height: 100%;
  }
  /* Retratos: recorte centrado en la cara (tercio superior) */
  .d .frame {
    border-radius: 50%;
    aspect-ratio: 1;
  }
  .d img {
    object-fit: cover;
    object-position: 50% 22%;
  }
  .d.sm {
    width: 48px;
  }
  .d.md {
    width: 72px;
  }
  .d.lg {
    width: min(220px, 42vw);
  }
  .d.lg .frame {
    border-radius: 24px;
    aspect-ratio: 4 / 5;
  }
  /* Mapas: fondo claro siempre (los trazados suelen ser líneas oscuras sobre transparente) */
  .c .frame {
    background: #f6f5f1;
    border-radius: 12px;
    padding: 6%;
  }
  .c img {
    object-fit: contain;
  }
  .c.sm {
    width: 96px;
  }
  .c.sm .frame {
    aspect-ratio: 4 / 3;
  }
  .c.md {
    width: 100%;
  }
  .c.md .frame {
    aspect-ratio: 16 / 9;
  }
  .c.lg {
    width: min(460px, 100%);
  }
  .c.lg .frame {
    aspect-ratio: 4 / 3;
  }
  .ini {
    font-weight: 800;
    letter-spacing: -0.02em;
    font-size: 1.1em;
  }
  .lg .ini {
    font-size: 3rem;
  }
  .sm .ini {
    font-size: 0.85rem;
  }
  .ico {
    width: 40%;
  }
  figcaption {
    margin-top: 0.35rem;
    font-size: 0.7rem;
    line-height: 1.3;
    color: var(--text-muted);
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
  }
  figcaption a {
    color: inherit;
    text-decoration: none;
  }
  figcaption a:hover {
    text-decoration: underline;
  }
  .cr {
    position: absolute;
    right: -2px;
    bottom: -2px;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    font: italic 700 10px/1 Georgia, serif;
    background: var(--surface-1);
    border: 1px solid var(--line);
    color: var(--text-muted);
    text-decoration: none;
    opacity: 0;
    transition: opacity 0.15s;
  }
  .ph:hover .cr,
  .cr:focus-visible {
    opacity: 1;
  }
  .c .cr {
    right: 6px;
    bottom: 6px;
  }
</style>
