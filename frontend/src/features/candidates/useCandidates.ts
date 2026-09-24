import { useCallback, useEffect, useMemo, useState } from 'react';
import { SEARCH_DEBOUNCE_MS } from '@/features/jobs/useApplications';
import { useDebounced, type ListStatus } from '@/features/jobs/useJobList';
import { ApiError } from '@/lib/api';
import type { CandidateSummary } from '@/types';
import { fetchCandidates, type CandidateQuery } from './api';

/**
 * Every candidate across every opening (T37), a page at a time, narrowed by
 * the server.
 *
 * `useJobList`'s shape: a question — the filters, plus a retry counter — and
 * an answer that says which question it answers, so loading is what it means
 * for the two to disagree. A new filter is a new question: the rows and the
 * cursor of the old one are never carried over, because under the new filter
 * they are results that do not match it.
 */
export interface CandidateList {
  candidates: CandidateSummary[];
  status: ListStatus;
  error: ApiError | null;
  hasMore: boolean;
  isLoadingMore: boolean;
  loadMore: () => void;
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
  search,
  sort,
}: CandidateQuery): CandidateList {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  // A typed word is one request, not one per keystroke.
  const debouncedSearch = useDebounced(search ?? '', SEARCH_DEBOUNCE_MS);
  // Spelled out field by field so the question only changes when a filter
  // does, not whenever the caller builds a new object.
  const question = useMemo<Question>(
    () => ({
      query: { opening, decision, status, search: debouncedSearch || undefined, sort },
      attempt,
    }),
    [opening, decision, status, debouncedSearch, sort, attempt],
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

  const loadMore = useCallback(() => {
    if (!isCurrent || answer.cursor === null || isLoadingMore) return;
    setIsLoadingMore(true);

    fetchCandidates({ ...question.query, cursor: answer.cursor })
      .then((page) => {
        setAnswer((previous) =>
          previous?.question !== question
            ? previous
            : {
                ...previous,
                candidates: [...previous.candidates, ...page.items],
                cursor: page.nextCursor,
              },
        );
      })
      .catch((cause: unknown) => {
        // The rows already on screen stay; failing to fetch page two is no
        // reason to take page one away.
        setAnswer((previous) =>
          previous?.question !== question ? previous : { ...previous, error: asApiError(cause) },
        );
      })
      .finally(() => setIsLoadingMore(false));
  }, [isCurrent, answer, isLoadingMore, question]);

  const retry = useCallback(() => setAttempt((previous) => previous + 1), []);

  return {
    candidates: isCurrent ? answer.candidates : [],
    status: listStatus,
    error: isCurrent ? answer.error : null,
    hasMore: isCurrent && answer.cursor !== null,
    isLoadingMore,
    loadMore,
    retry,
  };
}

function asApiError(cause: unknown): ApiError {
  return cause instanceof ApiError
    ? cause
    : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' });
}
