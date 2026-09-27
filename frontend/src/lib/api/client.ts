import { apiBaseUrl } from '@/lib/env';
import { ApiError, ErrorCode } from './ApiError';
import { PROBLEM_MEDIA_TYPE, parseProblem } from './problem';

/**
 * The one way this app talks to the API.
 *
 * Every call carries the session cookie, every refusal arrives as an `ApiError`,
 * and a 401 is dealt with in one place rather than in each screen that might
 * see one. Nothing here knows about a specific endpoint: those live with the
 * feature that owns them, so a screen imports its own calls and not a file that
 * grows to hold all of them.
 */

/** `include`, not `same-origin`: the API is on another origin, a different port
 * locally, a different service deployed, so `same-origin` would send no cookie
 * and every call would answer 401. The server's CORS allow-list is what makes
 * this legal; a wildcard would not. */
const CREDENTIALS: RequestCredentials = 'include';

type Listener = () => void;
const sessionExpiredListeners = new Set<Listener>();

/**
 * Called whenever the API says the caller is not authenticated.
 *
 * **The one place a 401 is handled.** Screens do not check for it: the app
 * subscribes once, routing to login is `AuthProvider`'s job (T09a.2), so a
 * new endpoint cannot forget to. Returns the unsubscribe function.
 */
export function onSessionExpired(listener: Listener): () => void {
  sessionExpiredListeners.add(listener);
  return () => sessionExpiredListeners.delete(listener);
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  /** Sent as JSON. Use `formData` for a file instead. */
  body?: unknown;
  /** A multipart body, for uploads. The browser sets the boundary itself, so
   * `Content-Type` is deliberately not set when this is used. */
  formData?: FormData;
  signal?: AbortSignal;
}

/**
 * One request. Resolves with the parsed body, or rejects with `ApiError`.
 *
 * `T` is asserted, not validated: the server's schema is the contract, and a
 * runtime check of every response is a second copy of it to keep in step. What
 * is validated is the *error* shape, because that is what the UI branches on.
 */
export function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', signal } = options;
  return method === 'GET' ? sharedGet<T>(path, signal) : send<T>(path, options);
}

/** A GET on the wire, and how many callers are still waiting for it. */
interface InFlight {
  answer: Promise<unknown>;
  controller: AbortController;
  callers: number;
  abortTimer?: ReturnType<typeof setTimeout>;
}

const inFlight = new Map<string, InFlight>();

/**
 * One request per path however many callers ask for it at once, **and a caller
 * that gives up does not cancel it while somebody else still wants it.**
 *
 * Without this every screen's first requests showed up twice in the network
 * tab, the first one red and cancelled: React's development double-mount runs
 * an effect, its cleanup, and the effect again, so the first fetch was aborted
 * the moment it started and a second one sent. Here the abort is put off to
 * the next task, and the remount, which comes before it, joins the request
 * already running. A caller that really leaves (the screen changed) still
 * cancels it, a task later, once nobody has joined.
 *
 * Only for GET: reading twice is the same as reading once, sending a form
 * twice is not.
 */
function sharedGet<T>(path: string, signal: AbortSignal | undefined): Promise<T> {
  if (signal?.aborted) return Promise.reject(abortReason(signal));

  let entry = inFlight.get(path);
  if (!entry) {
    const controller = new AbortController();
    const created: InFlight = {
      controller,
      callers: 0,
      answer: send(path, { signal: controller.signal }).finally(() => {
        if (inFlight.get(path) === created) inFlight.delete(path);
      }),
    };
    inFlight.set(path, created);
    entry = created;
  }
  const shared = entry;
  shared.callers += 1;
  clearTimeout(shared.abortTimer);

  return new Promise<T>((resolve, reject) => {
    const leave = () => {
      reject(abortReason(signal));
      shared.callers -= 1;
      if (shared.callers > 0) return;
      shared.abortTimer = setTimeout(() => {
        if (shared.callers > 0) return;
        if (inFlight.get(path) === shared) inFlight.delete(path);
        shared.controller.abort();
      });
    };
    signal?.addEventListener('abort', leave, { once: true });
    shared.answer.then(
      (value) => {
        signal?.removeEventListener('abort', leave);
        resolve(value as T);
      },
      (cause: unknown) => {
        signal?.removeEventListener('abort', leave);
        reject(cause);
      },
    );
  });
}

function abortReason(signal: AbortSignal | undefined): unknown {
  return signal?.reason ?? new DOMException('The operation was aborted.', 'AbortError');
}

async function send<T>(path: string, options: RequestOptions): Promise<T> {
  const { method = 'GET', body, formData, signal } = options;

  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      method,
      credentials: CREDENTIALS,
      signal,
      // Only for a JSON body. A multipart one needs the boundary the browser
      // generates, and setting the header by hand would strip it.
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: formData ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch (cause) {
    // `fetch` rejects only when nothing answered: offline, DNS, or a CORS
    // refusal, which the browser reports as a network failure rather than
    // telling the page what it really was.
    if (cause instanceof DOMException && cause.name === 'AbortError') throw cause;
    throw new ApiError({
      status: 0,
      code: ErrorCode.networkFailure,
      message: 'Could not reach the server. Check your connection and try again.',
    });
  }

  if (!response.ok) throw await toApiError(response);

  // 204, and any other answer with nothing in it.
  if (response.status === 204 || response.headers.get('Content-Length') === '0') {
    return undefined as T;
  }
  return (await response.json()) as T;
}

async function toApiError(response: Response): Promise<ApiError> {
  if (response.status === 401) {
    // Announced before the error is thrown, so the app is already on its way to
    // the login screen while the calling screen unwinds.
    for (const listener of sessionExpiredListeners) listener();
  }

  const problem = isProblem(response) ? parseProblem(await readJson(response)) : null;
  if (problem) return ApiError.fromProblem(problem, retryAfter(response));

  // Not from this API: a proxy's HTML error page, an empty 502, a gateway
  // timeout. The status is all there is to go on, and it is enough to say
  // something true.
  return new ApiError({
    status: response.status,
    code: `HTTP_${response.status}`,
    message: `The server returned an unexpected ${response.status} response.`,
    traceId: response.headers.get('X-Trace-Id') ?? undefined,
  });
}

/**
 * `Retry-After` in seconds, when the server sent one.
 *
 * Only the delta-seconds form: this API sends that, and the HTTP-date form would
 * be read against a clock that may be wrong by more than the wait itself.
 * Unreadable or absent means the caller says something vaguer instead of
 * inventing a number.
 */
function retryAfter(response: Response): number | undefined {
  const header = response.headers.get('Retry-After');
  if (header === null) return undefined;
  const seconds = Number(header);
  return Number.isFinite(seconds) && seconds >= 0 ? seconds : undefined;
}

function isProblem(response: Response): boolean {
  return response.headers.get('Content-Type')?.startsWith(PROBLEM_MEDIA_TYPE) ?? false;
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    // A body that claimed to be JSON and was not. Falls through to the
    // status-only error above rather than throwing over a bad error response.
    return null;
  }
}
