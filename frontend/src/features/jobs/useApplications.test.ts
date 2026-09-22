import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { ApplicationSummary } from '@/types';
import { useApplications } from './useApplications';

/**
 * The CVs on an opening, and the poll that keeps them current.
 *
 * The polling is the part worth protecting, and both halves of it are. It has
 * to **run** while a worker still has something, or a batch sits there looking
 * finished until somebody reloads. And it has to **stop** — when everything has
 * landed, and also when nothing is changing at all, because a worker that is
 * down (or a task nothing is registered to answer, which is every CV until
 * T17) would otherwise leave a tab asking the same question every four seconds
 * until it is closed.
 */

const { fetchApplications } = vi.hoisted(() => ({ fetchApplications: vi.fn() }));
vi.mock('./api', () => ({ fetchApplications }));

const POLL_MS = 4000;
const MAX_STILL_POLLS = 30;

function application(overrides: Partial<ApplicationSummary> = {}): ApplicationSummary {
  return {
    id: 'app-1',
    cvFileName: 'priya.pdf',
    status: 'SCREENED',
    failureReason: null,
    candidateName: 'Priya Sharma',
    candidateEmail: 'priya@example.test',
    candidatePhoneNumber: '+919820000000',
    decision: 'PASS',
    ...overrides,
  };
}

function answering(items: ApplicationSummary[], nextCursor: string | null = null): void {
  fetchApplications.mockResolvedValue({ items, nextCursor });
}

afterEach(() => {
  fetchApplications.mockReset();
  vi.useRealTimers();
});

/** Lets the poll's timer fire and its request settle. */
async function tick(): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_MS);
  });
}

describe('useApplications', () => {
  it('reports the opening’s CVs', async () => {
    answering([application(), application({ id: 'app-2', cvFileName: 'rahul.pdf' })]);

    const { result } = renderHook(() => useApplications('job-1'));

    expect(result.current.status).toBe('loading');
    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(result.current.applications).toHaveLength(2);
    expect(fetchApplications).toHaveBeenCalledWith(
      'job-1',
      { limit: 100 },
      expect.any(AbortSignal),
    );
  });

  it('does not poll when every CV has already been decided', async () => {
    vi.useFakeTimers();
    answering([application()]);

    const { result } = renderHook(() => useApplications('job-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(result.current.watching).toBe(false);

    await tick();
    await tick();

    // The first fetch and nothing else: there is nothing left to watch for.
    expect(fetchApplications).toHaveBeenCalledTimes(1);
  });

  it('keeps asking while a CV is still being screened, and stops once it lands', async () => {
    vi.useFakeTimers();
    answering([application({ status: 'PROCESSING', decision: null })]);

    const { result } = renderHook(() => useApplications('job-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(result.current.watching).toBe(true);

    await tick();
    expect(fetchApplications).toHaveBeenCalledTimes(2);

    // The worker finishes: the next answer has a decision on it.
    answering([application({ status: 'SCREENED', decision: 'REVIEW' })]);
    await tick();
    expect(fetchApplications).toHaveBeenCalledTimes(3);

    await tick();
    await tick();
    // Nothing is in flight any more, so the loop is over rather than idling.
    expect(fetchApplications).toHaveBeenCalledTimes(3);
    expect(result.current.watching).toBe(false);
    expect(result.current.applications[0].decision).toBe('REVIEW');
  });

  it('gives up on a list that never changes, and says so', async () => {
    vi.useFakeTimers();
    // Exactly what every CV looks like until T17 registers the task: uploaded,
    // and nothing is ever going to move it.
    answering([application({ status: 'UPLOADED', decision: null, candidateName: null })]);

    const { result } = renderHook(() => useApplications('job-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));

    for (let poll = 0; poll < MAX_STILL_POLLS + 5; poll += 1) await tick();

    // Bounded, rather than one request every four seconds until the tab closes.
    expect(fetchApplications.mock.calls.length).toBeLessThanOrEqual(MAX_STILL_POLLS + 1);
    expect(result.current.gaveUp).toBe(true);
    // And not pretending the list is final — the screen offers a refresh.
    expect(result.current.watching).toBe(false);
  });

  it('starts watching again when the list is refreshed', async () => {
    vi.useFakeTimers();
    answering([application({ status: 'UPLOADED', decision: null })]);

    const { result } = renderHook(() => useApplications('job-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    for (let poll = 0; poll < MAX_STILL_POLLS + 1; poll += 1) await tick();
    expect(result.current.gaveUp).toBe(true);

    const before = fetchApplications.mock.calls.length;
    await act(async () => {
      result.current.refresh();
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(fetchApplications.mock.calls.length).toBeGreaterThan(before);
    expect(result.current.gaveUp).toBe(false);
  });

  it('keeps the list already on screen when a poll fails', async () => {
    vi.useFakeTimers();
    answering([application({ status: 'PROCESSING', decision: null })]);

    const { result } = renderHook(() => useApplications('job-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(result.current.applications).toHaveLength(1);

    fetchApplications.mockRejectedValue(
      new ApiError({ status: 0, code: 'NETWORK_FAILURE', message: 'Could not reach the server.' }),
    );
    await tick();

    // Ninety CVs are not worth throwing away because one poll timed out.
    expect(result.current.applications).toHaveLength(1);
    expect(result.current.status).toBe('error');
    expect(result.current.watching).toBe(false);
  });

  it('reports an opening that is not the caller’s as missing, not as a failure', async () => {
    fetchApplications.mockRejectedValue(
      new ApiError({ status: 404, code: 'NOT_FOUND', message: 'No such job.' }),
    );

    const { result } = renderHook(() => useApplications('job-1'));

    await waitFor(() => expect(result.current.status).toBe('error'));
    expect(result.current.isMissing).toBe(true);
  });

  it('says when there are more CVs than the page holds', async () => {
    answering([application()], 'cursor-1');

    const { result } = renderHook(() => useApplications('job-1'));

    await waitFor(() => expect(result.current.hasMore).toBe(true));
  });
});
