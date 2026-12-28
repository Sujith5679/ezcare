import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: Number(process.env.EZCARE_UI_PORT ?? 5180),
    strictPort: true,
    proxy: { '/api': { target: `http://127.0.0.1:${process.env.EZCARE_API_PORT ?? 8780}` } },
  },
})
