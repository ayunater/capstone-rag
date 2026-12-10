import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The Python API is a separate process on 127.0.0.1:8765. In development Vite
// proxies /api there, so the browser sees one origin and there is no CORS in
// the path. `npm run build` writes web/dist, which src/server.py serves.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': 'http://127.0.0.1:8765',
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
})
