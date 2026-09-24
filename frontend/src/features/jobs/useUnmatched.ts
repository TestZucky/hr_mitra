import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/lib/api';
import type { ApplicationSummary } from '@/types';
import { fetchUnmatched } from './api';
import type { ListStatus } from './useJobList';

/**
 * The CVs sent from the jobs list that matched no opening (T35.1), a page at a
 * time.
 *
 * `useJobList`'s shape without the search: this list is only ever a handful
 * long until the all-candidates page takes it over, and a search box over a
 * handful is furniture.
 */
export interface UnmatchedList {
  applications: ApplicationSummary[];
  status: ListStatus;
  error: ApiError | null;
  hasMore: boolean;
  isLoadingMore: boolean;
  loadMore: () => void;
  retry: () => void;
}

/** Bumped by `retry`; the answer on hand is current only if it was to this. */
interface Question {
  attempt: number;
}

interface Answer {
  question: Question;
  applications: ApplicationSummary[];
  cursor: string | null;
  error: ApiError | null;
}

export function useUnmatched(): UnmatchedList {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const question = useMemo<Question>(() => ({ attempt }), [attempt]);

  useEffect(() => {
    const controller = new AbortController();

    fetchUnmatched(null, controller.signal)
      .then((page) =>
        setAnswer({ question, applications: page.items, cursor: page.nextCursor, error: null }),
      )
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setAnswer({ question, applications: [], cursor: null, error: asApiError(cause) });
      });

    return () => controller.abort();
  }, [question]);

  const isCurrent = answer !== null && answer.question === question;
  const status: ListStatus = !isCurrent ? 'loading' : answer.error ? 'error' : 'ready';

  const loadMore = useCallback(() => {
    if (!isCurrent || answer.cursor === null || isLoadingMore) return;
    setIsLoadingMore(true);

    fetchUnmatched(answer.cursor)
      .then((page) => {
        setAnswer((previous) =>
          previous?.question !== question
            ? previous
            : {
                ...previous,
                applications: [...previous.applications, ...page.items],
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
    applications: isCurrent ? answer.applications : [],
    status,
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
