import path from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const flaskTarget = 'http://127.0.0.1:5000';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          'react-vendor': ['react', 'react-dom'],
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': flaskTarget,
      '/login': flaskTarget,
      '/logout': flaskTarget,
      '/transaction': flaskTarget,
      '/account': flaskTarget,
      '/budget': flaskTarget,
      '/goals': flaskTarget,
      '/investment': flaskTarget,
      '/settings': flaskTarget,
      '/report/pdf': flaskTarget,
      '/report/export': flaskTarget,
      '/static': flaskTarget,
    },
  },
});
