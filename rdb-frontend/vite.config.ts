import { defineConfig, loadEnv } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'

const env = loadEnv("all", false);
const apiHost = env.VITE_API_HOST || 'localhost';
const apiPort = env.VITE_API_PORT || '8000';
const apiTarget = `http://${apiHost}:${apiPort}`;

// https://vite.dev/config/
export default defineConfig({
  plugins: [svelte()],
  resolve: {
    // Consume the TC workspace package from source, while published packages
    // resolve their built dist-lib output via the default svelte condition.
    conditions: ["source", "module", "browser", "development|production"],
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
