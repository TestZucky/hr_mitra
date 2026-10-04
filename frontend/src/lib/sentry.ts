/**
 * The two parts of the Sentry SDK this app uses, and nothing else.
 *
 * `errorReporting.ts` loads this module on demand rather than `@sentry/react`
 * itself: a dynamic import of the whole package is a namespace the bundler
 * cannot trim, so session replay and the feedback widget, neither ever
 * turned on, came with it (475 KB, on every public page, 2026-10-04). Named
 * re-exports let it drop what is not used.
 */
export { captureException, init } from '@sentry/react';
