/// <reference types="vitest/config" />
import { fileURLToPath, URL } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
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
