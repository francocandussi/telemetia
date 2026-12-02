// @ts-check
import { defineConfig } from 'astro/config';
import svelte from '@astrojs/svelte';

// En local el sitio va en la raíz (http://localhost:4321/).
// GitHub Pages lo sirve en /telemetria/: el workflow compila con BASE_PATH=/telemetria
const base = process.env.BASE_PATH ?? '/';

export default defineConfig({
  site: 'https://francocandussi.github.io',
  base,
  integrations: [svelte()],
  trailingSlash: 'ignore',
  build: { inlineStylesheets: 'auto' },
  prefetch: { prefetchAll: true, defaultStrategy: 'hover' },
});
