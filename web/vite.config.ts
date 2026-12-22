import tailwindcss from '@tailwindcss/vite'
import viteReact from '@vitejs/plugin-react'
import { fileURLToPath, URL } from 'node:url'
import { defineConfig, type Plugin } from 'vite'

// The repo root index.html is the built preview; in dev, serve the real source entry (app.html) at /.
function serveAppEntryInDev(): Plugin {
  return {
    name: 'serve-app-entry-in-dev',
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        if (req.url === '/' || req.url?.startsWith('/?')) req.url = `/app.html${req.url.slice(1)}`
        next()
      })
    },
  }
}

export default defineConfig({
  base: './',
  plugins: [tailwindcss(), viteReact(), serveAppEntryInDev()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  build: {
    outDir: 'dist',
    rollupOptions: { input: fileURLToPath(new URL('./app.html', import.meta.url)) },
  },
  server: { host: '127.0.0.1', port: 5174, strictPort: false },
})
