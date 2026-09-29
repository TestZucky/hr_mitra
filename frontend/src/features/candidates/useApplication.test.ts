import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { ApplicationDetail } from '@/types';
import { useApplication } from './useApplication';

/**
 * One candidate, and the poll that keeps the page current.
 *
 * The polling is the part worth protecting, and both halves of it are: it has
 * to **run** while the worker still has the CV, an HR can open a candidate
 * seconds after uploading it, and a page stuck on "screening in progress"
 * until somebody reloads is worse than the list they clicked through from,
 * and it has to **stop**, both when the CV lands and when nothing is changing
 * at all, so a worker that is down does not cost a request every four seconds
 * for the rest of the day.
 */

const { fetchApplication } = vi.hoisted(() => ({ fetchApplication: vi.fn() }));
vi.mock('./api', () => ({ fetchApplication }));

const POLL_MS = 4000;
const MAX_STILL_POLLS = 30;

function detail(overrides: Partial<ApplicationDetail> = {}): ApplicationDetail {
  return {
    id: 'app-1',
    job: { id: 'job-1', title: 'Senior Backend Engineer' },
    cvFileName: 'priya-sharma-cv.pdf',
    status: 'SCREENED',
    failureReason: null,
    overriddenAt: null,
    updatedAt: '2026-09-22T10:00:00Z',
    candidateName: 'Priya Sharma',
    candidateEmail: 'priya@example.test',
    candidatePhoneNumber: '+919820000000',
    candidate: {
      currentRole: 'Backend Engineer',
      location: 'Pune',
      totalExperienceYears: 6,
      skills: ['Python'],
    },
    screening: null,
    history: [],
    prescreenQuestions: null,
    ...overrides,
  };
}

afterEach(() => {
  fetchApplication.mockReset();
  vi.useRealTimers();
});

/** Lets the poll's timer fire and its request settle. */
async function tick(): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_MS);
  });
}

describe('useApplication', () => {
  it('reports the candidate once it arrives', async () => {
    fetchApplication.mockResolvedValue(detail());

    const { result } = renderHook(() => useApplication('app-1'));

    expect(result.current.status).toBe('loading');
    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(result.current.application?.candidateName).toBe('Priya Sharma');
    expect(fetchApplication).toHaveBeenCalledWith('app-1', expect.any(AbortSignal));
  });

  it('does not poll a CV that has already been screened', async () => {
    vi.useFakeTimers();
    fetchApplication.mockResolvedValue(detail());

    const { result } = renderHook(() => useApplication('app-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(result.current.watching).toBe(false);

    await tick();
    await tick();

    expect(fetchApplication).toHaveBeenCalledTimes(1);
  });

  it('keeps asking while the CV is being read, and stops once it lands', async () => {
    vi.useFakeTimers();
    fetchApplication.mockResolvedValue(detail({ status: 'PROCESSING' }));

    const { result } = renderHook(() => useApplication('app-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(result.current.watching).toBe(true);

    await tick();
    expect(fetchApplication).toHaveBeenCalledTimes(2);

    fetchApplication.mockResolvedValue(
      detail({ status: 'SCREENED', updatedAt: '2026-09-22T10:00:30Z' }),
    );
    await tick();
    await tick();

    // Three requests: the loop is over rather than idling.
    expect(fetchApplication).toHaveBeenCalledTimes(3);
    expect(result.current.watching).toBe(false);
    expect(result.current.application?.status).toBe('SCREENED');
  });

  it('gives up on a CV that never moves, and says so', async () => {
    vi.useFakeTimers();
    fetchApplication.mockResolvedValue(detail({ status: 'UPLOADED' }));

    const { result } = renderHook(() => useApplication('app-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));

    for (let poll = 0; poll < MAX_STILL_POLLS + 5; poll += 1) await tick();

    expect(fetchApplication.mock.calls.length).toBeLessThanOrEqual(MAX_STILL_POLLS + 1);
    expect(result.current.gaveUp).toBe(true);
    // And not pretending the CV is finished, the page offers a refresh.
    expect(result.current.watching).toBe(false);
  });

  it('starts watching again when the page is refreshed', async () => {
    vi.useFakeTimers();
    fetchApplication.mockResolvedValue(detail({ status: 'UPLOADED' }));

    const { result } = renderHook(() => useApplication('app-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    for (let poll = 0; poll < MAX_STILL_POLLS + 1; poll += 1) await tick();
    expect(result.current.gaveUp).toBe(true);

    const before = fetchApplication.mock.calls.length;
    await act(async () => {
      result.current.refresh();
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(fetchApplication.mock.calls.length).toBeGreaterThan(before);
    expect(result.current.gaveUp).toBe(false);
  });

  it('keeps the candidate on screen when a poll fails', async () => {
    vi.useFakeTimers();
    fetchApplication.mockResolvedValue(detail({ status: 'PROCESSING' }));

    const { result } = renderHook(() => useApplication('app-1'));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(result.current.application).not.toBeNull();

    fetchApplication.mockRejectedValue(
      new ApiError({ status: 0, code: 'NETWORK_FAILURE', message: 'Could not reach the server.' }),
    );
    await tick();

    // A CV somebody is reading is not worth throwing away because one poll
    // timed out. The error is shown beside it, not instead of it.
    expect(result.current.application?.cvFileName).toBe('priya-sharma-cv.pdf');
    expect(result.current.status).toBe('error');
    expect(result.current.watching).toBe(false);
  });

  it('reports a candidate that is not the caller’s as missing, not as a failure', async () => {
    fetchApplication.mockRejectedValue(
      new ApiError({ status: 404, code: 'NOT_FOUND', message: 'No such application.' }),
    );

    const { result } = renderHook(() => useApplication('app-1'));

    await waitFor(() => expect(result.current.status).toBe('error'));
    // Nothing to retry: the same question would get the same answer.
    expect(result.current.isMissing).toBe(true);
  });
});
