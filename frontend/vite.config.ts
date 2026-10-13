import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    // Vite rejects unrecognized Host headers by default (DNS-rebinding
    // protection). localhost/127.0.0.1 are always allowed regardless; this
    // adds the tunnel hostnames (`make tunnel` = localtunnel, `make
    // tunnel-cf` = Cloudflare quick tunnel, root Makefile) — harmless for
    // plain local dev since nothing else sends a Host header matching these.
    allowedHosts: ['.loca.lt', '.trycloudflare.com'],
  },
})
