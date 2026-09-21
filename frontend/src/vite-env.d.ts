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
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
