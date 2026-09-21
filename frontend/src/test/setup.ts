// Registers `toBeInTheDocument`, `toHaveTextContent` and the rest on `expect`.
// Asserting on `textContent` by hand works and reads nothing like what the test
// is about.
import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

/**
 * What every test in this project starts from.
 *
 * `globals: false` in `vite.config.ts`, so a test imports `describe`, `it` and
 * `expect` explicitly. That costs one line per file and saves configuring ESLint
 * and TypeScript to know about names that exist only while tests run.
 */

afterEach(() => {
  // Unmounts what a test rendered, so one test's DOM is not the next one's
  // starting state. React Testing Library does this itself only when globals
  // are on, and they are not.
  cleanup();
  // A test that stubbed `fetch` or a timer does not leave it stubbed for the
  // next one — the usual cause of a suite that passes alone and fails in order.
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
