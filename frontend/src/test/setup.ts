import { afterEach, vi } from 'vitest';

/**
 * What every test in this project starts from.
 *
 * `globals: false` in `vite.config.ts`, so a test imports `describe`, `it` and
 * `expect` explicitly. That costs one line per file and saves configuring ESLint
 * and TypeScript to know about names that exist only while tests run.
 */

afterEach(() => {
  // A test that stubbed `fetch` or a timer does not leave it stubbed for the
  // next one — the usual cause of a suite that passes alone and fails in order.
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
