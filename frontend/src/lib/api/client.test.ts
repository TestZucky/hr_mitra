import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from './ApiError';
import { onSessionExpired, request } from './client';

/**
 * `request()` against a stubbed `fetch`.
 *
 * What is worth protecting here is the behaviour a screen depends on and cannot
 * see: that every call carries credentials, that a 401 is announced in one
 * place, and that a response which is *not* from this API still becomes a
 * usable error rather than an exception from `JSON.parse`.
 */

function respond(
  body: unknown,
  { status = 200, contentType = 'application/problem+json', headers = {} } = {},
): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': contentType, ...headers },
  });
}

/**
 * Decides by `Response`, not by `Error`: a `DOMException`, which is what an
 * abort is, does not extend `Error` in jsdom, so testing for one would quietly
 * hand the rejection back as though it were a reply.
 */
function stubFetch(outcome: Response | Error) {
  // Typed as `fetch`, so `mock.calls` carries its real arguments and an
  // assertion about what was sent is checked rather than cast.
  const fetchMock = vi.fn<typeof fetch>(() =>
    outcome instanceof Response ? Promise.resolve(outcome) : Promise.reject(outcome),
  );
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

const UNAUTHORIZED = { title: 'Authentication required', status: 401, code: 'UNAUTHENTICATED' };

describe('request', () => {
  it('sends the session cookie on every call', async () => {
    // `same-origin` would send nothing: the API is on another origin in every
    // environment, so this is the difference between working and a 401 on
    // everything.
    const fetchMock = stubFetch(respond({ ok: true }, { contentType: 'application/json' }));

    await request('/health/live');

    expect(fetchMock.mock.calls[0]?.[1]).toMatchObject({ credentials: 'include' });
  });

  it('sends a JSON body with the matching content type', async () => {
    const fetchMock = stubFetch(respond(undefined, { status: 204 }));

    await request('/auth/login', { method: 'POST', body: { email: 'a@b.test' } });

    const init = fetchMock.mock.calls[0]?.[1];
    expect(init?.method).toBe('POST');
    expect(init?.body).toBe('{"email":"a@b.test"}');
    expect(init?.headers).toEqual({ 'Content-Type': 'application/json' });
  });

  it('leaves the content type alone for a multipart body', async () => {
    // The browser has to set it, because only it knows the boundary. Setting
    // the header by hand is how an upload arrives unparseable.
    const fetchMock = stubFetch(respond({}, { contentType: 'application/json' }));
    const formData = new FormData();
    formData.append('file', new Blob(['x']), 'jd.pdf');

    await request('/jobs/1/jd', { method: 'PUT', formData });

    const init = fetchMock.mock.calls[0]?.[1];
    expect(init?.headers).toBeUndefined();
    expect(init?.body).toBe(formData);
  });

  it('turns a problem document into an ApiError', async () => {
    stubFetch(
      respond(
        {
          title: 'Request validation failed',
          status: 422,
          code: 'VALIDATION_ERROR',
          detail: 'The maximum salary must be at least the minimum.',
          errors: [{ field: 'salaryMaxLpa', message: 'must be at least the minimum salary' }],
          traceId: 'abc123',
        },
        { status: 422 },
      ),
    );

    const error = await request('/jobs', { method: 'POST' }).catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    const apiError = error as ApiError;
    expect(apiError.status).toBe(422);
    expect(apiError.code).toBe('VALIDATION_ERROR');
    expect(apiError.message).toBe('The maximum salary must be at least the minimum.');
    expect(apiError.fieldError('salaryMaxLpa')).toBe('must be at least the minimum salary');
    expect(apiError.traceId).toBe('abc123');
  });

  it('reads Retry-After off a 429', async () => {
    stubFetch(
      respond(
        { title: 'Too many requests', status: 429, code: 'TOO_MANY_REQUESTS' },
        {
          status: 429,
          headers: { 'Retry-After': '279' },
        },
      ),
    );

    const error = (await request('/auth/login').catch((caught: unknown) => caught)) as ApiError;

    expect(error.retryAfterSeconds).toBe(279);
  });

  it('ignores a Retry-After it cannot read as seconds', async () => {
    // The HTTP-date form is valid HTTP and this API never sends it. Guessing at
    // it against a clock that may be wrong is worse than saying nothing.
    stubFetch(
      respond(
        { title: 'Too many requests', status: 429, code: 'TOO_MANY_REQUESTS' },
        {
          status: 429,
          headers: { 'Retry-After': 'Wed, 21 Oct 2026 07:28:00 GMT' },
        },
      ),
    );

    const error = (await request('/auth/login').catch((caught: unknown) => caught)) as ApiError;

    expect(error.retryAfterSeconds).toBeUndefined();
  });

  it('falls back to the status when the body is not from this API', async () => {
    // A proxy's HTML error page. The old shape of this bug is a `JSON.parse`
    // exception thrown while handling the real failure.
    stubFetch(new Response('<html>502 Bad Gateway</html>', { status: 502 }));

    const error = (await request('/jobs').catch((caught: unknown) => caught)) as ApiError;

    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(502);
    expect(error.code).toBe('HTTP_502');
  });

  it('falls back when a body claims to be a problem and is not valid JSON', async () => {
    stubFetch(
      new Response('truncated{', {
        status: 500,
        headers: { 'Content-Type': 'application/problem+json' },
      }),
    );

    const error = (await request('/jobs').catch((caught: unknown) => caught)) as ApiError;

    expect(error.status).toBe(500);
    expect(error.code).toBe('HTTP_500');
  });

  it('reports a request that never got an answer as a network failure', async () => {
    stubFetch(new TypeError('Failed to fetch'));

    const error = (await request('/jobs').catch((caught: unknown) => caught)) as ApiError;

    expect(error.isNetworkFailure).toBe(true);
    expect(error.status).toBe(0);
    expect(error.message).toMatch(/connection/i);
  });

  it('lets an abort through rather than dressing it as a failure', async () => {
    // A cancelled request is not an error to show anybody, the screen that
    // cancelled it has moved on.
    stubFetch(new DOMException('The operation was aborted.', 'AbortError'));

    const error = await request('/auth/me').catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(DOMException);
    expect(error).not.toBeInstanceOf(ApiError);
  });

  it('returns nothing for a 204', async () => {
    stubFetch(respond(undefined, { status: 204 }));

    await expect(request('/auth/logout', { method: 'POST' })).resolves.toBeUndefined();
  });
});

describe('onSessionExpired', () => {
  const subscriptions: Array<() => void> = [];
  afterEach(() => {
    subscriptions.splice(0).forEach((unsubscribe) => unsubscribe());
  });

  function subscribe(listener: () => void) {
    subscriptions.push(onSessionExpired(listener));
  }

  it('announces a 401 from anywhere, so no screen has to check for one', async () => {
    const expired = vi.fn();
    subscribe(expired);
    stubFetch(respond(UNAUTHORIZED, { status: 401 }));

    await request('/jobs').catch(() => {});

    expect(expired).toHaveBeenCalledTimes(1);
  });

  it('says nothing about a failure that is not a 401', async () => {
    const expired = vi.fn();
    subscribe(expired);
    stubFetch(respond({ title: 'Not found', status: 404, code: 'NOT_FOUND' }, { status: 404 }));

    await request('/jobs/nope').catch(() => {});

    expect(expired).not.toHaveBeenCalled();
  });

  it('stops announcing once unsubscribed', async () => {
    const expired = vi.fn();
    const unsubscribe = onSessionExpired(expired);
    unsubscribe();
    stubFetch(respond(UNAUTHORIZED, { status: 401 }));

    await request('/jobs').catch(() => {});

    expect(expired).not.toHaveBeenCalled();
  });
});

describe('request, a GET asked for again before it has answered', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  /** A `fetch` that answers only when told to, and reports whether it was aborted. */
  function stubPendingFetch() {
    let answer: (response: Response) => void = () => {};
    let aborted = false;
    const fetchMock = vi.fn<typeof fetch>(
      (_input, init) =>
        new Promise<Response>((resolve, reject) => {
          answer = resolve;
          init?.signal?.addEventListener('abort', () => {
            aborted = true;
            reject(new DOMException('aborted', 'AbortError'));
          });
        }),
    );
    vi.stubGlobal('fetch', fetchMock);
    return { fetchMock, answer: (response: Response) => answer(response), aborted: () => aborted };
  }

  it('is one request, not cancelled, when a remount takes over from an unmount', async () => {
    // React's development double-mount: effect, cleanup, effect, in one go.
    // This used to be a cancelled request and a second one in the network tab.
    const pending = stubPendingFetch();
    const first = new AbortController();
    const dropped = request('/jobs', { signal: first.signal });
    first.abort();
    const kept = request<{ ok: boolean }>('/jobs', { signal: new AbortController().signal });

    pending.answer(respond({ ok: true }, { contentType: 'application/json' }));

    await expect(kept).resolves.toEqual({ ok: true });
    await expect(dropped).rejects.toMatchObject({ name: 'AbortError' });
    expect(pending.fetchMock).toHaveBeenCalledTimes(1);
    expect(pending.aborted()).toBe(false);
  });

  it('is still cancelled when the only caller leaves for good', async () => {
    vi.useFakeTimers();
    const pending = stubPendingFetch();
    const caller = new AbortController();
    const call = request('/jobs', { signal: caller.signal });

    const rejected = expect(call).rejects.toMatchObject({ name: 'AbortError' });
    caller.abort();
    await vi.runAllTimersAsync();

    await rejected;
    expect(pending.aborted()).toBe(true);
  });

  it('never shares a write', async () => {
    const fetchMock = stubFetch(respond(undefined, { status: 204 }));

    await Promise.all([
      request('/jobs', { method: 'POST', body: {} }),
      request('/jobs', { method: 'POST', body: {} }),
    ]);

    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
