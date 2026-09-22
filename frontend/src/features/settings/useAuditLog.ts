import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/lib/api';
import type { AuditCategory, AuditEntry } from '@/types';
import { fetchAuditLog } from './api';

/**
 * The caller's own history, one page at a time.
 *
 * The question-and-answer shape every list here uses: a question, and an answer
 * that names the question it answers, so loading is what it means for the two
 * to disagree rather than a flag somebody has to remember to turn off.
 *
 * **No polling.** The other lists watch rows a worker changes underneath them;
 * this one only grows when the reader themselves does something, and they
 * cannot be doing that while looking at this page. A page that refetched on a
 * timer would spend requests to show the reader their own act of reading —
 * except that reading is deliberately not recorded, so it would show nothing
 * at all.
 */

/** Fifty short lines fill a screen and read in runs. The API's own default. */
const PAGE_SIZE = 50;

export interface AuditLogState {
  entries: AuditEntry[];
  status: 'loading' | 'ready' | 'error';
  error: ApiError | null;
  hasMore: boolean;
  /** True while a *further* page is arriving, so what is read stays on screen. */
  isLoadingMore: boolean;
  loadMore: () => void;
  retry: () => void;
}

interface Question {
  category: AuditCategory | undefined;
  since: string | undefined;
  attempt: number;
}

interface Answer {
  question: Question;
  entries: AuditEntry[];
  cursor: number | null;
  error: ApiError | null;
}

export function useAuditLog(
  category: AuditCategory | undefined,
  since: string | undefined,
): AuditLogState {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [isLoadingMore, setIsLoadingMore] = useState(false);

  const question = useMemo<Question>(
    () => ({ category, since, attempt }),
    [category, since, attempt],
  );

  useEffect(() => {
    const controller = new AbortController();

    fetchAuditLog(
      { category: question.category, since: question.since, limit: PAGE_SIZE },
      controller.signal,
    )
      .then((page) => {
        setAnswer({ question, entries: page.items, cursor: page.nextCursor, error: null });
      })
      .catch((cause: unknown) => {
        // An abort means the question changed; whatever replaced this request
        // owns the state now.
        if (controller.signal.aborted) return;
        setAnswer({ question, entries: [], cursor: null, error: asApiError(cause) });
      });

    return () => controller.abort();
  }, [question]);

  const isCurrent = answer !== null && answer.question === question;

  const loadMore = useCallback(() => {
    if (!isCurrent || answer.cursor === null || isLoadingMore) return;
    setIsLoadingMore(true);

    fetchAuditLog({
      category: question.category,
      since: question.since,
      limit: PAGE_SIZE,
      cursor: answer.cursor,
    })
      .then((page) => {
        setAnswer((previous) =>
          previous?.question !== question
            ? previous
            : {
                ...previous,
                entries: [...previous.entries, ...page.items],
                cursor: page.nextCursor,
              },
        );
      })
      .catch((cause: unknown) => {
        // What is already read stays: failing to fetch an older page is no
        // reason to take back the recent ones.
        setAnswer((previous) =>
          previous?.question !== question ? previous : { ...previous, error: asApiError(cause) },
        );
      })
      .finally(() => setIsLoadingMore(false));
  }, [isCurrent, answer, isLoadingMore, question]);

  const retry = useCallback(() => setAttempt((previous) => previous + 1), []);

  return {
    entries: isCurrent ? answer.entries : [],
    status: !isCurrent ? 'loading' : answer.error ? 'error' : 'ready',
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
