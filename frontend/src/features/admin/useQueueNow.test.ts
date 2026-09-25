import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { QueueNow } from '@/types';
import { QUEUE_POLL_MS, useQueueNow } from './useQueueNow';

/**
 * The live counts' poll (T42). Both halves matter: it has to **run** while the
 * page is watched, and it has to **stop** while the page is hidden — a tab
 * left open in the background must not read Redis all night. Coming back asks
 * at once, and a failed poll keeps what was on screen and carries on.
 */

const { fetchQueueNow } = vi.hoisted(() => ({ fetchQueueNow: vi.fn() }));
vi.mock('./api', () => ({ fetchQueueNow }));

const QUEUE: QueueNow = { now: { waiting: 2, running: 1, scheduledRetries: 0 }, last24Hours: [] };

let visibility: DocumentVisibilityState = 'visible';

function setVisibility(value: DocumentVisibilityState): void {
  visibility = value;
  document.dispatchEvent(new Event('visibilitychange'));
}

async function wait(ms: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  visibility = 'visible';
  vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visibility);
  fetchQueueNow.mockReset().mockResolvedValue(QUEUE);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe('useQueueNow', () => {
  it('asks again every few seconds while the page is visible', async () => {
    const { result } = renderHook(() => useQueueNow());
    await wait(0);
    expect(result.current.queue).toEqual(QUEUE);

    await wait(QUEUE_POLL_MS);
    await wait(QUEUE_POLL_MS);

    expect(fetchQueueNow).toHaveBeenCalledTimes(3);
  });

  it('stops while the page is hidden, and asks at once when it is back', async () => {
    renderHook(() => useQueueNow());
    await wait(0);

    act(() => setVisibility('hidden'));
    await wait(QUEUE_POLL_MS * 10);
    expect(fetchQueueNow).toHaveBeenCalledTimes(1);

    act(() => setVisibility('visible'));
    await wait(0);
    expect(fetchQueueNow).toHaveBeenCalledTimes(2);
  });

  it('keeps what it showed when a poll fails, and carries on', async () => {
    const { result } = renderHook(() => useQueueNow());
    await wait(0);

    fetchQueueNow.mockRejectedValueOnce(
      new ApiError({
        status: 503,
        code: 'SERVICE_UNAVAILABLE',
        message: 'The queue cannot be read right now.',
      }),
    );
    await wait(QUEUE_POLL_MS);
    expect(result.current.queue).toEqual(QUEUE);
    expect(result.current.error?.status).toBe(503);

    await wait(QUEUE_POLL_MS);
    expect(result.current.error).toBeNull();
  });
});
