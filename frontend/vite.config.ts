import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    cors: false,
    allowedHosts: [
      'tracing-dividing-guy.ngrok-free.dev',
      'unwrapped-nautical-granular.ngrok-free.dev',
      '.ngrok-free.dev',
      '.ngrok-free.app',
      '.trycloudflare.com',
    ],
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/ws': {
        target: 'ws://127.0.0.1:8000',
        ws: true,
      },
      '/tracker.js': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/static/tracker': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
});
