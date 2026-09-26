import { useCallback, useEffect, useMemo, useState } from 'react';
import { asApiError } from '@/features/admin/useAdminOverview';
import type { ApiError } from '@/lib/api';
import type { Interview } from '@/types';
import { fetchInterview } from './api';

/**
 * The candidate's interview (D21), asked once per visit and again on
 * `refresh` — `useAdminOverview`'s shape: a question and an answer that says
 * which question it answers, so loading is derived.
 */
export interface InterviewState {
  interview: Interview | null;
  status: 'loading' | 'ready' | 'error';
  error: ApiError | null;
  refresh: () => void;
  apply: (interview: Interview) => void;
}

interface Answer {
  question: { applicationId: string; attempt: number };
  interview: Interview | null;
  error: ApiError | null;
}

export function useInterview(applicationId: string): InterviewState {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const question = useMemo(() => ({ applicationId, attempt }), [applicationId, attempt]);

  useEffect(() => {
    const controller = new AbortController();
    fetchInterview(applicationId, controller.signal)
      .then((interview) => setAnswer({ question, interview, error: null }))
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setAnswer({ question, interview: null, error: asApiError(cause) });
      });
    return () => controller.abort();
  }, [applicationId, question]);

  const refresh = useCallback(() => setAttempt((previous) => previous + 1), []);
  const apply = useCallback(
    (interview: Interview) => setAnswer({ question, interview, error: null }),
    [question],
  );

  if (answer === null || answer.question !== question) {
    return { interview: null, status: 'loading', error: null, refresh, apply };
  }
  return {
    interview: answer.interview,
    status: answer.error ? 'error' : 'ready',
    error: answer.error,
    refresh,
    apply,
  };
}
