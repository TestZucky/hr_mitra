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

/**
 * Where the API is.
 *
 * Compiled in at build time, so it is the address the *browser* uses — not a
 * service name on a private network. Empty means the page's own origin, which
 * nothing uses today: the frontend and the API are two origins in every
 * environment (D7), and that is why the API has a CORS allow-list at all.
 *
 * No trailing slash, so callers can write `request('/jobs')` and get one `/`.
 */
export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');
