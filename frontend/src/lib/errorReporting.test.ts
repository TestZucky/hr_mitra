import { afterEach, describe, expect, it, vi } from 'vitest';

/**
 * Reporting a crash without reporting somebody (T28.2).
 *
 * The two things worth a test are both absences. **Nothing is sent, and
 * nothing is even downloaded, without a DSN**, a tracker reporting a
 * developer's own typos buries the crashes that happened to a real person, and
 * a dev build should not carry the SDK at all. And what *is* sent has been
 * through `beforeSend`: a report says a crash happened, not who it happened to.
 */

const { init } = vi.hoisted(() => ({ init: vi.fn() }));
vi.mock('@sentry/react', () => ({ init }));

afterEach(() => {
  vi.resetModules();
  init.mockReset();
});

interface BuildConfig {
  sentryDsn: string;
  isDevEnvironment?: boolean;
  release?: string;
}

/** Re-imports the module under a given build-time configuration, because the
 * values it reads are constants Vite substitutes at build time. */
async function startWith(env: BuildConfig) {
  vi.doMock('./env', () => ({ isDevEnvironment: true, release: 'unknown', ...env }));
  const { startErrorReporting } = await import('./errorReporting');
  return startErrorReporting();
}

describe('startErrorReporting', () => {
  it('sends nothing, and loads nothing, without a DSN', async () => {
    const started = await startWith({ sentryDsn: '' });

    expect(started).toBe(false);
    // Not merely "did not report", the SDK was never even imported, which is
    // what keeps it out of a build that will never use it.
    expect(init).not.toHaveBeenCalled();
  });

  it('names the environment and the build it is reporting from', async () => {
    const started = await startWith({
      sentryDsn: 'https://public@sentry.test/1',
      isDevEnvironment: false,
      release: 'abc123',
    });

    expect(started).toBe(true);
    expect(init).toHaveBeenCalledWith(
      expect.objectContaining({
        dsn: 'https://public@sentry.test/1',
        environment: 'prod',
        release: 'abc123',
        // The default would attach an IP address and cookies to every report.
        sendDefaultPii: false,
        tracesSampleRate: 0,
      }),
    );
  });

  it('strips whoever it happened to off the report', async () => {
    await startWith({ sentryDsn: 'https://public@sentry.test/1' });
    const { beforeSend } = init.mock.calls[0][0];

    const event = beforeSend({ user: { email: 'asha@northwind.test' }, message: 'boom' });

    expect(event.user).toBeUndefined();
    expect(event.message).toBe('boom');
  });

  it('drops console breadcrumbs, which can carry anything the page had in hand', async () => {
    await startWith({ sentryDsn: 'https://public@sentry.test/1' });
    const { beforeBreadcrumb } = init.mock.calls[0][0];

    // A stray `console.log` in a screen full of candidates' personal data.
    expect(beforeBreadcrumb({ category: 'console', message: 'Priya Sharma' })).toBeNull();
    // Navigation and requests carry URLs and status codes, ids at worst, and
    // the trail of what somebody was doing when it broke.
    expect(beforeBreadcrumb({ category: 'navigation', data: {} })).not.toBeNull();
  });

  it("masks a candidate's interview token, their only way into the interview", async () => {
    await startWith({ sentryDsn: 'https://public@sentry.test/1' });
    const { beforeSend, beforeBreadcrumb } = init.mock.calls[0][0];

    const event = beforeSend({ request: { url: 'https://hrmitra.test/interview/Abc_123-xyz' } });
    const fetched = beforeBreadcrumb({
      category: 'fetch',
      data: { url: '/api/interviews/Abc_123-xyz/start', status_code: 500 },
    });
    const moved = beforeBreadcrumb({
      category: 'navigation',
      data: { from: '/interview/Abc_123-xyz', to: '/applications/42' },
    });

    expect(event.request.url).toBe('https://hrmitra.test/interview/***');
    expect(fetched.data).toEqual({ url: '/api/interviews/***/start', status_code: 500 });
    expect(moved.data).toEqual({ from: '/interview/***', to: '/applications/42' });
  });
});
