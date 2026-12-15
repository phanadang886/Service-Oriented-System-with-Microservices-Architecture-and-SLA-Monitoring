import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Cấu hình proxy dev về API Gateway của bản demo.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        // .env publishes the gateway on 18081; keep this explicit so the
        // standalone Vite demo reaches the same backend as Docker frontend.
        target: 'http://localhost:18081',
        changeOrigin: true,
        secure: false,
      }
    }
  }
})
