/// <reference types="vitest/config" />
import { fileURLToPath, URL } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      // `npm run dev` serves the app but not the API, and since D11 the app
      // calls `/api` on its own origin. This is the dev server standing in for
      // the nginx in the built image, so the path the browser uses is the same
      // one in both — and a cookie set here is set on this origin, which is
      // what makes signing in work without CORS.
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: false,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  test: {
    // A DOM, because the client builds `Response` and `FormData` objects and
    // reads headers off them. Node alone would need all three faked.
    environment: 'jsdom',
    // A test imports `describe`, `it` and `expect` rather than finding them in
    // scope, so nothing else has to be taught about them.
    globals: false,
    setupFiles: ['./src/test/setup.ts'],
    // Beside the module they cover, so a file and its test move together and a
    // module with none is visible in the directory listing.
    include: ['src/**/*.test.{ts,tsx}'],
  },
});
