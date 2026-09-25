import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/lib/api';
import type { AdminOverview } from '@/types';
import { fetchOverview } from './api';

/**
 * The owner's counts, asked once per visit.
 *
 * `useJob`'s shape: a question — only a retry counter here — and an answer
 * that says which question it answers, so loading is derived rather than a
 * flag somebody has to remember to turn off.
 */
export interface OverviewState {
  overview: AdminOverview | null;
  status: 'loading' | 'ready' | 'error';
  error: ApiError | null;
  retry: () => void;
}

interface Answer {
  question: { attempt: number };
  overview: AdminOverview | null;
  error: ApiError | null;
}

export function useAdminOverview(): OverviewState {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const question = useMemo(() => ({ attempt }), [attempt]);

  useEffect(() => {
    const controller = new AbortController();
    fetchOverview(controller.signal)
      .then((overview) => setAnswer({ question, overview, error: null }))
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setAnswer({ question, overview: null, error: asApiError(cause) });
      });
    return () => controller.abort();
  }, [question]);

  const retry = useCallback(() => setAttempt((previous) => previous + 1), []);

  if (answer === null || answer.question !== question) {
    return { overview: null, status: 'loading', error: null, retry };
  }
  return {
    overview: answer.overview,
    status: answer.error ? 'error' : 'ready',
    error: answer.error,
    retry,
  };
}

export function asApiError(cause: unknown): ApiError {
  return cause instanceof ApiError
    ? cause
    : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' });
}
