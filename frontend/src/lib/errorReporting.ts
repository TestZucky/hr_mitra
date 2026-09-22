import { isDevEnvironment, release, sentryDsn } from './env';

/**
 * Reporting a crash in somebody's browser, without reporting somebody (T28.2).
 *
 * The API's errors reach a log the moment they happen. A browser's do not: a
 * component that throws leaves a blank screen, the person closes the tab, and
 * nobody ever knows. This is the only way that becomes something anybody finds
 * out about before a customer writes in.
 *
 * **Loaded only when there is a DSN**, with a dynamic import, so the SDK is a
 * separate chunk the browser never fetches in a build without one — a
 * development build stays as small as it was, and so does any environment that
 * has not configured it.
 *
 * **What is deliberately not sent.** `sendDefaultPii` stays off, so no IP
 * address and no cookies. There is no user context: a report says a crash
 * happened, not who it happened to — the trace id already ties a session's
 * requests together on the server, and it names nobody. Breadcrumbs keep the
 * URL a person was on, which for this product is `/applications/{uuid}` — an
 * id, not a name, in a product whose screens carry candidates' personal data
 * everywhere else.
 */
export async function startErrorReporting(): Promise<boolean> {
  if (!sentryDsn) return false;

  // Imported here rather than at the top of the file: a static import puts the
  // whole SDK in the main bundle whether or not it will ever be used.
  const Sentry = await import('@sentry/react');

  Sentry.init({
    dsn: sentryDsn,
    environment: isDevEnvironment ? 'dev' : 'prod',
    release,
    sendDefaultPii: false,
    // Errors only. Tracing measures ordinary page loads and carries their
    // parameters — a different feature with a different privacy question.
    tracesSampleRate: 0,
    beforeSend: (event) => {
      // Whoever it happened to is not part of the report.
      delete event.user;
      return event;
    },
    beforeBreadcrumb: (breadcrumb) => {
      // A `console.log` left in by accident can carry anything the page had in
      // hand — a candidate's name, a CV's text. The other kinds (navigation,
      // fetch, clicks) carry URLs and status codes, which are ids at worst.
      return breadcrumb.category === 'console' ? null : breadcrumb;
    },
  });
  return true;
}
