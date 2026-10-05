import { useCallback, useEffect, useMemo, useState } from 'react';
import { asApiError } from '@/features/admin/useAdminOverview';
import { fetchAttention, fetchCandidates, type CandidateQuery } from '@/features/candidates/api';
import { fetchJobs } from '@/features/jobs/api';
import type { ApiError } from '@/lib/api';
import type { AttentionCounts, AttentionPile, CandidateSummary, Job } from '@/types';

/** Everything on the overview, in one round of requests. */
export interface Overview {
  /** What is waiting on the HR, counted by the API across every opening
   * still in use. */
  attention: AttentionCounts;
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

/** Each card's pile, as the API names it, for marking it done. */
export const ATTENTION_PILE = {
  toReview: 'TO_REVIEW',
  interviewsToDecide: 'INTERVIEW_TO_DECIDE',
  expiredInterviews: 'EXPIRED_INTERVIEW',
  noAiCall: 'NO_AI_CALL',
  shortlisted: 'SHORTLISTED',
  unreadable: 'UNREADABLE',
} as const satisfies Record<keyof AttentionCounts, AttentionPile>;

/** The candidates list each count is the size of, which is where its card
 * links: the API counts with the same filters, closed and archived openings
 * and the ones marked done left out. */
export const ATTENTION_QUERIES = {
  toReview: { status: 'SCREENED', decision: 'REVIEW', active: true, undone: 'TO_REVIEW' },
  interviewsToDecide: { interview: 'UNSURE', active: true, undone: 'INTERVIEW_TO_DECIDE' },
  expiredInterviews: { interview: 'EXPIRED', active: true, undone: 'EXPIRED_INTERVIEW' },
  noAiCall: { interview: 'NO_LINK', active: true, undone: 'NO_AI_CALL' },
  shortlisted: { status: 'SHORTLISTED', active: true, undone: 'SHORTLISTED' },
  unreadable: { status: 'FAILED', active: true, undone: 'UNREADABLE' },
} as const satisfies Record<keyof AttentionCounts, CandidateQuery>;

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
    Promise.all([
      fetchAttention(signal),
      fetchJobs({ status: 'OPEN', limit: JOB_CARDS }, signal),
      fetchCandidates({ limit: RECENT_ROWS }, signal),
    ])
      .then(([attention, jobs, recent]) =>
        setAnswer({
          question,
          overview: { attention, openJobs: jobs.items, recent: recent.items },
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
