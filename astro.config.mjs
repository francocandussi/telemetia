// @ts-check
import { defineConfig } from 'astro/config';
import svelte from '@astrojs/svelte';

// GitHub Pages sirve el sitio en https://francocandussi.github.io/telemetia/
// Para otro hosting en la raíz: BASE_PATH=/ npm run build
const base = process.env.BASE_PATH ?? '/telemetia';

export default defineConfig({
  site: 'https://francocandussi.github.io',
  base,
  integrations: [svelte()],
  trailingSlash: 'ignore',
  build: { inlineStylesheets: 'auto' },
  prefetch: { prefetchAll: true, defaultStrategy: 'hover' },
});
