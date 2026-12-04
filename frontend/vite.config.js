import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// `npm run build` writes straight into backend/web, which Flask serves.
export default defineConfig({
  plugins: [react()],
  build: { outDir: '../backend/web', emptyOutDir: true },
  server: { proxy: { '/api': 'http://127.0.0.1:5000' } },
});
