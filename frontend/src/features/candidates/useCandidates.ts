import { useCallback, useEffect, useMemo, useState } from 'react';
import { SEARCH_DEBOUNCE_MS } from '@/features/jobs/useApplications';
import { useDebounced, type ListStatus } from '@/features/jobs/useJobList';
import { ApiError } from '@/lib/api';
import { usePageTrail } from '@/lib/usePageTrail';
import type { CandidateSummary } from '@/types';
import { fetchCandidates, type CandidateQuery } from './api';

/**
 * Every candidate across every opening (T37), a page at a time, narrowed by
 * the server.
 *
 * `useJobList`'s shape: a question, the filters, plus a retry counter, and
 * an answer that says which question it answers, so loading is what it means
 * for the two to disagree. A new filter is a new question: the rows and the
 * cursor of the old one are never carried over, because under the new filter
 * they are results that do not match it.
 */
/** Small enough to scan, since nothing here needs a whole upload on one page
 * the way an opening's watched list does. */
export const CANDIDATES_PAGE_SIZE = 25;

export interface CandidateList {
  candidates: CandidateSummary[];
  status: ListStatus;
  error: ApiError | null;
  /** Zero-based page on screen. */
  page: number;
  hasPrevious: boolean;
  hasNext: boolean;
  previous: () => void;
  next: () => void;
  retry: () => void;
}

interface Question {
  query: CandidateQuery;
  attempt: number;
}

interface Answer {
  question: Question;
  candidates: CandidateSummary[];
  cursor: string | null;
  error: ApiError | null;
}

export function useCandidates({
  opening,
  decision,
  status,
  interview,
  active,
  undone,
  search,
  sort,
}: CandidateQuery): CandidateList {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  // A typed word is one request, not one per keystroke.
  const debouncedSearch = useDebounced(search ?? '', SEARCH_DEBOUNCE_MS);
  // Previous / Next, starting over whenever a filter changes (see `usePageTrail`).
  const trail = usePageTrail(
    JSON.stringify([opening, decision, status, interview, active, undone, debouncedSearch, sort]),
  );
  // Spelled out field by field so the question only changes when a filter
  // does, not whenever the caller builds a new object.
  const question = useMemo<Question>(
    () => ({
      query: {
        opening,
        decision,
        status,
        interview,
        active,
        undone,
        search: debouncedSearch || undefined,
        sort,
        limit: CANDIDATES_PAGE_SIZE,
        cursor: trail.cursor ?? undefined,
      },
      attempt,
    }),
    [
      opening,
      decision,
      status,
      interview,
      active,
      undone,
      debouncedSearch,
      sort,
      trail.cursor,
      attempt,
    ],
  );

  useEffect(() => {
    const controller = new AbortController();

    fetchCandidates(question.query, controller.signal)
      .then((page) =>
        setAnswer({ question, candidates: page.items, cursor: page.nextCursor, error: null }),
      )
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setAnswer({ question, candidates: [], cursor: null, error: asApiError(cause) });
      });

    return () => controller.abort();
  }, [question]);

  const isCurrent = answer !== null && answer.question === question;
  const listStatus: ListStatus = !isCurrent ? 'loading' : answer.error ? 'error' : 'ready';

  const next = useCallback(() => {
    if (isCurrent && answer.cursor !== null) trail.next(answer.cursor);
  }, [isCurrent, answer, trail]);

  const retry = useCallback(() => setAttempt((previous) => previous + 1), []);

  return {
    candidates: isCurrent ? answer.candidates : [],
    status: listStatus,
    error: isCurrent ? answer.error : null,
    page: trail.index,
    hasPrevious: trail.index > 0,
    hasNext: isCurrent && answer.cursor !== null,
    previous: trail.previous,
    next,
    retry,
  };
}

function asApiError(cause: unknown): ApiError {
  return cause instanceof ApiError
    ? cause
    : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' });
}
