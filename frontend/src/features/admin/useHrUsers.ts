import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ListStatus } from '@/features/jobs/useJobList';
import type { ApiError } from '@/lib/api';
import type { AdminHrUser } from '@/types';
import { fetchHrUsers } from './api';
import { asApiError } from './useAdminOverview';

/**
 * Every HR, newest first, a page at a time — `useCandidates` without the
 * filters. The question is only a retry counter; "load more" appends to the
 * answer it belongs to, and a failed next page keeps the rows already shown.
 */
export interface HrUserList {
  hrUsers: AdminHrUser[];
  status: ListStatus;
  error: ApiError | null;
  hasMore: boolean;
  isLoadingMore: boolean;
  loadMore: () => void;
  retry: () => void;
}

interface Answer {
  question: { attempt: number };
  hrUsers: AdminHrUser[];
  cursor: string | null;
  error: ApiError | null;
}

export function useHrUsers(): HrUserList {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const question = useMemo(() => ({ attempt }), [attempt]);

  useEffect(() => {
    const controller = new AbortController();
    fetchHrUsers(undefined, controller.signal)
      .then((page) =>
        setAnswer({ question, hrUsers: page.items, cursor: page.nextCursor, error: null }),
      )
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setAnswer({ question, hrUsers: [], cursor: null, error: asApiError(cause) });
      });
    return () => controller.abort();
  }, [question]);

  const isCurrent = answer !== null && answer.question === question;

  const loadMore = useCallback(() => {
    if (!isCurrent || answer.cursor === null || isLoadingMore) return;
    setIsLoadingMore(true);
    fetchHrUsers(answer.cursor)
      .then((page) =>
        setAnswer((previous) =>
          previous?.question !== question
            ? previous
            : {
                ...previous,
                hrUsers: [...previous.hrUsers, ...page.items],
                cursor: page.nextCursor,
              },
        ),
      )
      .catch((cause: unknown) =>
        setAnswer((previous) =>
          previous?.question !== question ? previous : { ...previous, error: asApiError(cause) },
        ),
      )
      .finally(() => setIsLoadingMore(false));
  }, [isCurrent, answer, isLoadingMore, question]);

  const retry = useCallback(() => setAttempt((previous) => previous + 1), []);

  return {
    hrUsers: isCurrent ? answer.hrUsers : [],
    status: !isCurrent ? 'loading' : answer.error ? 'error' : 'ready',
    error: isCurrent ? answer.error : null,
    hasMore: isCurrent && answer.cursor !== null,
    isLoadingMore,
    loadMore,
    retry,
  };
}
