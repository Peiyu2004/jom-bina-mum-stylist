import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [vue(), tailwindcss()],
  server: {
    host: '0.0.0.0',
    proxy: {
      '/api': process.env.API_PROXY_TARGET || 'http://localhost:5000',
      '/uploads': process.env.API_PROXY_TARGET || 'http://localhost:5000',
    },
  }
});