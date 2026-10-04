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
 * separate chunk the browser never fetches in a build without one, a
 * development build stays as small as it was, and so does any environment that
 * has not configured it.
 *
 * **What is deliberately not sent.** `sendDefaultPii` stays off, so no IP
 * address and no cookies. There is no user context: a report says a crash
 * happened, not who it happened to, the trace id already ties a session's
 * requests together on the server, and it names nobody. Breadcrumbs keep the
 * URL a person was on, which for this product is `/applications/{uuid}`, an
 * id, not a name, in a product whose screens carry candidates' personal data
 * everywhere else. **The one URL that is a credential is masked**: a
 * candidate's interview link, `/interview/<token>`, and the calls its page
 * makes, `/api/interviews/<token>/...`, the same pattern nginx masks in its log.
 */
let started = false;

const INTERVIEW_TOKEN = /(\/interviews?\/)[^/?#\s]+/g;

/** `value` with any interview token in it replaced by `***`. */
export function masked(value: string): string {
  return value.replace(INTERVIEW_TOKEN, '$1***');
}

export async function startErrorReporting(): Promise<boolean> {
  if (!sentryDsn) return false;

  // Imported here rather than at the top of the file: a static import puts the
  // SDK in the main bundle whether or not it will ever be used. Through
  // `./sentry`, which names the two parts used, so the chunk is only those.
  const Sentry = await import('./sentry');

  Sentry.init({
    dsn: sentryDsn,
    environment: isDevEnvironment ? 'dev' : 'prod',
    release,
    sendDefaultPii: false,
    // Errors only. Tracing measures ordinary page loads and carries their
    // parameters, a different feature with a different privacy question.
    tracesSampleRate: 0,
    beforeSend: (event) => {
      // Whoever it happened to is not part of the report.
      delete event.user;
      if (event.request?.url) event.request.url = masked(event.request.url);
      if (event.transaction) event.transaction = masked(event.transaction);
      return event;
    },
    beforeBreadcrumb: (breadcrumb) => {
      // A `console.log` left in by accident can carry anything the page had in
      // hand, a candidate's name, a CV's text. The other kinds (navigation,
      // fetch, clicks) carry URLs and status codes, which are ids at worst,
      // once an interview token is masked out of them.
      if (breadcrumb.category === 'console') return null;
      if (breadcrumb.data) {
        breadcrumb.data = Object.fromEntries(
          Object.entries(breadcrumb.data).map(([key, value]) => [
            key,
            typeof value === 'string' ? masked(value) : value,
          ]),
        );
      }
      return breadcrumb;
    },
  });
  started = true;
  return true;
}

/**
 * Report an error the app caught itself.
 *
 * React swallows what an error boundary catches, that is the whole point of
 * one, so a crash handled by `AppErrorBoundary` never reaches the global
 * handler and would otherwise be the one failure nothing hears about. This is
 * how it gets there anyway.
 *
 * Does nothing without a DSN, and never throws: it is called from a catch, and
 * a reporter that fails inside one turns a handled crash back into an
 * unhandled one.
 */
export async function reportError(
  error: unknown,
  context?: Record<string, unknown>,
): Promise<void> {
  if (!started) return;
  try {
    const Sentry = await import('./sentry');
    Sentry.captureException(error, context ? { extra: context } : undefined);
  } catch {
    // Nothing to do. The screen has already told the person something went
    // wrong, which is the part that matters to them.
  }
}
