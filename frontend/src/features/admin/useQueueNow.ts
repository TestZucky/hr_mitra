import { useEffect, useState } from 'react';
import type { ApiError } from '@/lib/api';
import type { QueueNow } from '@/types';
import { fetchQueueNow } from './api';
import { asApiError } from './useAdminOverview';

/** How often the live counts are asked for while the page is on screen. */
export const QUEUE_POLL_MS = 5000;

export interface QueueNowState {
  queue: QueueNow | null;
  /** The last poll failed. What was already on screen stays, marked stale. */
  error: ApiError | null;
}

/**
 * The queue's live counts, asked for every few seconds **while the page is
 * visible and not at all while it is hidden** (T42) — a tab left open in the
 * background is not a reason to read Redis all night. Coming back to it asks
 * at once rather than waiting out the interval.
 *
 * A failed poll keeps what was shown and says so, and the next poll carries
 * on: the page is watched, and one timeout is not a reason to stop watching.
 */
export function useQueueNow(): QueueNowState {
  const [state, setState] = useState<QueueNowState>({ queue: null, error: null });

  useEffect(() => {
    let timer: number | undefined;
    let controller: AbortController | null = null;

    const stop = () => {
      window.clearTimeout(timer);
      controller?.abort();
    };

    const ask = () => {
      stop();
      if (document.visibilityState !== 'visible') return;
      const current = new AbortController();
      controller = current;
      fetchQueueNow(current.signal)
        .then((queue) => setState({ queue, error: null }))
        .catch((cause: unknown) => {
          if (current.signal.aborted) return;
          setState((previous) => ({ ...previous, error: asApiError(cause) }));
        })
        .finally(() => {
          if (!current.signal.aborted) timer = window.setTimeout(ask, QUEUE_POLL_MS);
        });
    };

    const onVisibility = () => (document.visibilityState === 'visible' ? ask() : stop());

    ask();
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      stop();
    };
  }, []);

  return state;
}
