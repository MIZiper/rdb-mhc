import { defineConfig, loadEnv } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'

const env = loadEnv("all", false);
const apiHost = env.VITE_API_HOST || 'localhost';
const apiPort = env.VITE_API_PORT || '8000';
const apiTarget = `http://${apiHost}:${apiPort}`;

// https://vite.dev/config/
export default defineConfig({
  plugins: [svelte()],
  optimizeDeps: {
    // Source-published Svelte packages can contain .svelte.ts rune modules;
    // vite-plugin-svelte's dev dependency optimizer does not preprocess TS.
    exclude: ["@mizip/tc"],
  },
  server: {
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
      }
    }
  }
})
