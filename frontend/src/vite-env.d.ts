/// <reference types="vite/client" />

/**
 * Build-time configuration, documented in `.env.development` and
 * `.env.production`. Everything here is compiled into the bundle and is public:
 * a URL or a flag belongs here, a credential never does.
 */
interface ImportMetaEnv {
  /** `dev` or `prod`; see `src/lib/env.ts`. Anything else counts as prod. */
  readonly VITE_APP_ENV: string;
  /** The API origin the browser calls. Empty means the page's own origin. */
  readonly VITE_API_BASE_URL: string;
  /** Where browser errors are reported (T28.2). **Empty sends nothing
   * anywhere**, and the SDK is then never even downloaded. A DSN is a public
   * value by design, it identifies a project to write to, not an account to
   * read from. */
  readonly VITE_SENTRY_DSN: string;
  /** The commit this bundle was built from, so a report names the deploy that
   * caused it. `unknown` outside a built image. */
  readonly VITE_GIT_SHA: string;
  /** The Product health dashboard an owner links to (T41a); empty hides it. */
  readonly VITE_HEALTH_DASHBOARD_URL: string;
  /** Cloudflare Turnstile's site key, public by design: signup, "send a new
   * code" and "forgot password" prove they come from a browser. **Empty shows
   * no check** and sends no token, which is local; prod's API requires one. */
  readonly VITE_TURNSTILE_SITE_KEY: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
