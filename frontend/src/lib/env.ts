/**
 * Which environment this bundle was built for.
 *
 * Deliberately `VITE_APP_ENV` and not Vite's own `import.meta.env.PROD`: every
 * deployed environment is a production *build*, dev included, so `PROD` is true
 * in both and cannot tell them apart. This mirrors the backend's `APP_ENV`.
 *
 * Anything that is not exactly `dev` counts as prod, so a typo or a missing
 * value hides the badge rather than showing it. That is the safe direction, a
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
 * Compiled in at build time, so it is the address the *browser* uses, not a
 * service name on a private network. Empty means the page's own origin, which
 * nothing uses today: the frontend and the API are two origins in every
 * environment (D7), and that is why the API has a CORS allow-list at all.
 *
 * No trailing slash, so callers can write `request('/jobs')` and get one `/`.
 */
export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');

/**
 * Where browser errors are reported, and which build they came from (T28.2).
 *
 * Empty means **nothing is sent anywhere**, which is right for `npm run dev`:
 * a tracker that reports a developer's own typos buries the crashes that
 * happened to a real person.
 *
 * `release` is the commit the bundle was built from, the container takes it as
 * `--build-arg GIT_SHA`. Outside a built image it is `unknown`, which is
 * honest: a working tree is not a release.
 */
export const sentryDsn = import.meta.env.VITE_SENTRY_DSN ?? '';
export const release = import.meta.env.VITE_GIT_SHA || 'unknown';

/**
 * The Product health dashboard an owner's Profile page links to (T41a): the
 * Grafana dashboard locally, its Google Cloud counterpart once deployed. A full
 * address rather than a base plus a path, because the two live at nothing
 * alike. Empty hides the link, a link to nothing is worse than no link.
 */
export const healthDashboardUrl = import.meta.env.VITE_HEALTH_DASHBOARD_URL ?? '';

/** Turnstile's site key (`src/vite-env.d.ts`). Empty: no human check shown. */
export const turnstileSiteKey = import.meta.env.VITE_TURNSTILE_SITE_KEY ?? '';
