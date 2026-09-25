import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ListStatus } from '@/features/jobs/useJobList';
import type { ApiError } from '@/lib/api';
import type { QueueTaskRun, TaskState } from '@/types';
import { fetchQueueTasks } from './api';
import { asApiError } from './useAdminOverview';

/**
 * Every queue task, newest first, narrowed by task and state, a page at a
 * time — `useCandidates`' shape. A new filter is a new question, so the rows
 * of the old one are never carried over. **Not polled**: rows moving under
 * somebody paging through them is worse than a Refresh button.
 */
export interface QueueTaskList {
  runs: QueueTaskRun[];
  status: ListStatus;
  error: ApiError | null;
  hasMore: boolean;
  isLoadingMore: boolean;
  loadMore: () => void;
  /** Ask again from the first page — the Refresh button, and "try again". */
  refresh: () => void;
}

interface Question {
  task?: string;
  state?: TaskState;
  attempt: number;
}

interface Answer {
  question: Question;
  runs: QueueTaskRun[];
  cursor: number | null;
  error: ApiError | null;
}

export function useQueueTasks(task?: string, state?: TaskState): QueueTaskList {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const question = useMemo<Question>(() => ({ task, state, attempt }), [task, state, attempt]);

  useEffect(() => {
    const controller = new AbortController();
    fetchQueueTasks({ task: question.task, state: question.state }, controller.signal)
      .then((page) =>
        setAnswer({ question, runs: page.items, cursor: page.nextCursor, error: null }),
      )
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setAnswer({ question, runs: [], cursor: null, error: asApiError(cause) });
      });
    return () => controller.abort();
  }, [question]);

  const isCurrent = answer !== null && answer.question === question;

  const loadMore = useCallback(() => {
    if (!isCurrent || answer.cursor === null || isLoadingMore) return;
    setIsLoadingMore(true);
    fetchQueueTasks({ task: question.task, state: question.state, cursor: String(answer.cursor) })
      .then((page) =>
        setAnswer((previous) =>
          previous?.question !== question
            ? previous
            : { ...previous, runs: [...previous.runs, ...page.items], cursor: page.nextCursor },
        ),
      )
      .catch((cause: unknown) =>
        setAnswer((previous) =>
          previous?.question !== question ? previous : { ...previous, error: asApiError(cause) },
        ),
      )
      .finally(() => setIsLoadingMore(false));
  }, [isCurrent, answer, isLoadingMore, question]);

  const refresh = useCallback(() => setAttempt((previous) => previous + 1), []);

  return {
    runs: isCurrent ? answer.runs : [],
    status: !isCurrent ? 'loading' : answer.error ? 'error' : 'ready',
    error: isCurrent ? answer.error : null,
    hasMore: isCurrent && answer.cursor !== null,
    isLoadingMore,
    loadMore,
    refresh,
  };
}
