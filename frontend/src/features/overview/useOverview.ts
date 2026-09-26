import { useCallback, useEffect, useMemo, useState } from 'react';
import { asApiError } from '@/features/admin/useAdminOverview';
import { fetchCandidates, type CandidateQuery } from '@/features/candidates/api';
import { fetchJobs } from '@/features/jobs/api';
import type { ApiError } from '@/lib/api';
import type { CandidateSummary, Job } from '@/types';

/**
 * Everything on the overview, from endpoints that already exist.
 *
 * **The attention counts are pages, counted.** Nothing on the API counts
 * candidates by stage across openings, so each is one page of up to
 * `COUNT_LIMIT` rows under that stage's filter — exact below it, and said as
 * "100+" at it, which is the honest version of a number the page does not have.
 */
export const COUNT_LIMIT = 100;

/** How many of each: `more` when the page was full and there is another. */
export interface Tally {
  count: number;
  more: boolean;
}

export interface Overview {
  /** REVIEW verdicts nobody has decided on yet. */
  toReview: Tally;
  inTelephonicRound: Tally;
  inPhysicalInterview: Tally;
  openJobs: Job[];
  recent: CandidateSummary[];
}

export interface OverviewState {
  overview: Overview | null;
  status: 'loading' | 'ready' | 'error';
  error: ApiError | null;
  retry: () => void;
}

/** The first few open openings the overview shows as cards. */
const JOB_CARDS = 3;
const RECENT_ROWS = 5;

export const ATTENTION_QUERIES = {
  toReview: { status: 'SCREENED', decision: 'REVIEW' },
  inTelephonicRound: { status: 'TELEPHONIC_ROUND' },
  inPhysicalInterview: { status: 'SHORTLISTED' },
} as const satisfies Record<string, CandidateQuery>;

export function useOverview(): OverviewState {
  const [attempt, setAttempt] = useState(0);
  const question = useMemo(() => ({ attempt }), [attempt]);
  const [answer, setAnswer] = useState<{
    question: typeof question;
    overview: Overview | null;
    error: ApiError | null;
  } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const tally = (query: CandidateQuery) =>
      fetchCandidates({ ...query, limit: COUNT_LIMIT }, signal).then((page): Tally => ({
        count: page.items.length,
        more: page.nextCursor !== null,
      }));

    Promise.all([
      tally(ATTENTION_QUERIES.toReview),
      tally(ATTENTION_QUERIES.inTelephonicRound),
      tally(ATTENTION_QUERIES.inPhysicalInterview),
      fetchJobs({ status: 'OPEN', limit: JOB_CARDS }, signal),
      fetchCandidates({ limit: RECENT_ROWS }, signal),
    ])
      .then(([toReview, inTelephonicRound, inPhysicalInterview, jobs, recent]) =>
        setAnswer({
          question,
          overview: {
            toReview,
            inTelephonicRound,
            inPhysicalInterview,
            openJobs: jobs.items,
            recent: recent.items,
          },
          error: null,
        }),
      )
      .catch((cause: unknown) => {
        if (signal.aborted) return;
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
