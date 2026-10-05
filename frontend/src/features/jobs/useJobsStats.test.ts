import { act, renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { ApplicationStats } from '@/types';
import { useJobsStats } from './useJobsStats';

const { fetchApplicationStats } = vi.hoisted(() => ({ fetchApplicationStats: vi.fn() }));
vi.mock('./api', () => ({ fetchApplicationStats }));

/** Mirrors the hook's own pace and patience. */
const POLL_MS = 4000;
const MAX_STILL_POLLS = 30;

function stats(total: number): ApplicationStats {
  return {
    total,
    passed: 0,
    review: 0,
    rejected: 0,
    pending: total,
    invited: 0,
    attended: 0,
    waiting: 0,
    notAttended: 0,
    callPassed: 0,
    callUnsure: 0,
    callFailed: 0,
    shortlisted: 0,
    aiCallsUsed: 0,
  };
}

async function settle(ms = 0): Promise<void> {
  await act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
}

afterEach(() => {
  fetchApplicationStats.mockReset();
  vi.useRealTimers();
});

describe('useJobsStats', () => {
  it('asks once when no batch has been sent from the screen', async () => {
    vi.useFakeTimers();
    fetchApplicationStats.mockResolvedValue(stats(2));

    const { result } = renderHook(() => useJobsStats(['a', 'b']));
    await settle();
    await settle(POLL_MS * 3);

    expect(fetchApplicationStats).toHaveBeenCalledTimes(2);
    expect(result.current.a?.total).toBe(2);
  });

  it('follows a batch as the worker places it, keeping the old counts meanwhile', async () => {
    vi.useFakeTimers();
    fetchApplicationStats.mockResolvedValue(stats(2));
    const { result, rerender } = renderHook(({ batches }) => useJobsStats(['a'], batches), {
      initialProps: { batches: 0 },
    });
    await settle();

    // A batch lands: the counts already on screen stay while it is asked about.
    fetchApplicationStats.mockResolvedValue(stats(2));
    rerender({ batches: 1 });
    expect(result.current.a?.total).toBe(2);
    await settle();
    expect(fetchApplicationStats).toHaveBeenCalledTimes(2);

    // The worker places a CV in this opening a few seconds later.
    fetchApplicationStats.mockResolvedValue(stats(3));
    await settle(POLL_MS);
    expect(result.current.a?.total).toBe(3);
  });

  it('stops once the counts have been still for a while', async () => {
    vi.useFakeTimers();
    fetchApplicationStats.mockResolvedValue(stats(2));
    renderHook(() => useJobsStats(['a'], 1));
    await settle();

    await settle(POLL_MS * (MAX_STILL_POLLS + 5));
    // The first answer, then one per still poll until the patience runs out.
    expect(fetchApplicationStats).toHaveBeenCalledTimes(MAX_STILL_POLLS + 1);
  });
});
