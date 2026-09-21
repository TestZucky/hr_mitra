/**
 * Which environment this bundle was built for.
 *
 * Deliberately `VITE_APP_ENV` and not Vite's own `import.meta.env.PROD`: every
 * deployed environment is a production *build*, dev included, so `PROD` is true
 * in both and cannot tell them apart. This mirrors the backend's `APP_ENV`.
 *
 * Anything that is not exactly `dev` counts as prod, so a typo or a missing
 * value hides the badge rather than showing it. That is the safe direction — a
 * missing DEV badge is a puzzle, while a DEV badge on the real product is
 * something a user reports.
 *
 * Vite substitutes the literal string at build time, so this is a constant and
 * the bundler drops everything behind it from a production bundle.
 */
export const isDevEnvironment = import.meta.env.VITE_APP_ENV === 'dev';
