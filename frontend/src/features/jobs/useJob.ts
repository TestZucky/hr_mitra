import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/lib/api';
import type { Job } from '@/types';
import { fetchJob } from './api';

/**
 * One opening, fetched by id.
 *
 * Same shape as `useJobList`: a question, and an answer that says which
 * question it answers. Loading is what it means for those two to disagree,
 * rather than a flag somebody has to remember to turn off.
 */

export interface JobDetail {
  job: Job | null;
  status: 'loading' | 'ready' | 'error';
  error: ApiError | null;
  /** The job is not the caller's, or never existed — the API does not say which. */
  isMissing: boolean;
  retry: () => void;
  /** Show the opening a change came back as, without asking again — so saving
   * a detail does not blank the page to "Loading" while it is refetched. */
  apply: (job: Job) => void;
}

interface Answer {
  question: { jobId: string; attempt: number };
  job: Job | null;
  error: ApiError | null;
}

export function useJob(jobId: string): JobDetail {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);

  const question = useMemo(() => ({ jobId, attempt }), [jobId, attempt]);

  useEffect(() => {
    // No opening, nothing to ask for: a candidate page before its CV arrives,
    // or a CV that matched no opening. Asking anyway requests `/jobs/`.
    if (!question.jobId) return;
    const controller = new AbortController();

    fetchJob(question.jobId, controller.signal)
      .then((job) => setAnswer({ question, job, error: null }))
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setAnswer({ question, job: null, error: asApiError(cause) });
      });

    return () => controller.abort();
  }, [question]);

  const isCurrent = answer !== null && answer.question === question;
  const retry = useCallback(() => setAttempt((previous) => previous + 1), []);
  // Under the current question, so it counts as the answer rather than
  // starting another request.
  const apply = useCallback((job: Job) => setAnswer({ question, job, error: null }), [question]);

  if (!isCurrent) {
    return { job: null, status: 'loading', error: null, isMissing: false, retry, apply };
  }
  return {
    job: answer.job,
    status: answer.error ? 'error' : 'ready',
    error: answer.error,
    // A 404 is not a failure to report as one: the job is simply not there, and
    // "try again" would ask the same question and get the same answer.
    isMissing: answer.error?.status === 404,
    retry,
    apply,
  };
}

function asApiError(cause: unknown): ApiError {
  return cause instanceof ApiError
    ? cause
    : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' });
}
