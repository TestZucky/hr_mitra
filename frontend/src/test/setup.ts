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

/**
 * `<dialog>`, which jsdom renders but does not operate.
 *
 * It parses the element and gives it an `open` property, and then has no
 * `showModal` or `close` at all — so anything built on the native dialog
 * throws the moment it opens. The focus trap, the backdrop and the inert page
 * are the browser's and are not being tested here; what is, is that opening
 * one shows its contents and closing one takes them away, which is exactly
 * what `open` controls.
 *
 * Assigned only when missing, so a jsdom release that implements them properly
 * silently takes over.
 */
const dialog = globalThis.HTMLDialogElement?.prototype;
if (dialog && !dialog.showModal) {
  dialog.showModal = function showModal(this: HTMLDialogElement) {
    this.open = true;
  };
  dialog.show = function show(this: HTMLDialogElement) {
    this.open = true;
  };
  dialog.close = function close(this: HTMLDialogElement) {
    this.open = false;
    // The real one fires this, and `<Dialog>`'s `onClose` is how Esc and a
    // backdrop click get back to the component that opened it.
    this.dispatchEvent(new Event('close'));
  };
}
