import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/lib/api';
import type { Job } from '@/types';
import { fetchJobs } from './api';

/**
 * The jobs list's data: one page at a time, filtered by the server.
 *
 * A hook rather than a provider, because nothing outside the list needs this —
 * and a provider would turn the page's filters into global state the detail
 * page could read by accident.
 */

/** Long enough that a typed word is one request, short enough to feel immediate. */
export const SEARCH_DEBOUNCE_MS = 300;

export type ListStatus = 'loading' | 'ready' | 'error';

export interface JobList {
  jobs: Job[];
  status: ListStatus;
  error: ApiError | null;
  /** Whether the server said there is another page. */
  hasMore: boolean;
  /** True while a *further* page is arriving, so the list can stay on screen. */
  isLoadingMore: boolean;
  loadMore: () => void;
  retry: () => void;
}

/** What is currently being asked for. Everything below is "the answer to this,
 * or nothing yet" — which is what makes loading a derived fact rather than a
 * flag that can be left switched on. */
interface Question {
  search: string;
  /** Which list: the openings in play, or the ones put away. Part of the
   * question rather than a filter on the answer, because the two are separate
   * lists with separate cursors — paging one with the other's is nonsense.
   *
   * **There is no status here any more.** The jobs screen listed all of them
   * and let a badge on each row say which is which; a draft/open/closed tab
   * strip was three ways to hide two thirds of a list somebody came to see. The
   * API still takes `?status=`, and this can take it back when something asks. */
  archived: boolean;
  /** Bumped by `retry`, so the same question can be asked again. */
  attempt: number;
}

interface Answer {
  question: Question;
  jobs: Job[];
  cursor: string | null;
  error: ApiError | null;
}

export function useJobList(search: string, archived = false): JobList {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [isLoadingMore, setIsLoadingMore] = useState(false);

  const debouncedSearch = useDebounced(search, SEARCH_DEBOUNCE_MS);
  const question = useMemo<Question>(
    () => ({ search: debouncedSearch, archived, attempt }),
    [debouncedSearch, archived, attempt],
  );

  // The first page, and a fresh one whenever the question changes. Nothing is
  // carried over: old rows under a new filter are results that do not match it,
  // and an old cursor pages through the wrong list.
  useEffect(() => {
    const controller = new AbortController();

    fetchJobs({ search: question.search, archived: question.archived }, controller.signal)
      .then((page) => {
        setAnswer({ question, jobs: page.items, cursor: page.nextCursor, error: null });
      })
      .catch((cause: unknown) => {
        // An abort means the question changed; whatever replaced this request
        // owns the state now.
        if (controller.signal.aborted) return;
        setAnswer({ question, jobs: [], cursor: null, error: asApiError(cause) });
      });

    return () => controller.abort();
  }, [question]);

  // Derived, never assigned: the list is loading exactly while the answer on
  // hand is to some other question. A flag would have to be set in the effect
  // body, and cannot be wrong in only one direction — it can also be left on.
  const isCurrent = answer !== null && answer.question === question;
  const listStatus: ListStatus = !isCurrent ? 'loading' : answer.error ? 'error' : 'ready';

  const loadMore = useCallback(() => {
    if (!isCurrent || answer.cursor === null || isLoadingMore) return;
    setIsLoadingMore(true);

    fetchJobs({ search: question.search, archived: question.archived, cursor: answer.cursor })
      .then((page) => {
        setAnswer((previous) =>
          // Only if the question has not moved on underneath this: a page that
          // arrives after the filter changed belongs to a list nobody is
          // looking at.
          previous?.question !== question
            ? previous
            : { ...previous, jobs: [...previous.jobs, ...page.items], cursor: page.nextCursor },
        );
      })
      .catch((cause: unknown) => {
        // The rows already on screen stay. Failing to fetch page three is no
        // reason to take pages one and two away, so this records the error
        // without emptying the list.
        setAnswer((previous) =>
          previous?.question !== question ? previous : { ...previous, error: asApiError(cause) },
        );
      })
      .finally(() => setIsLoadingMore(false));
  }, [isCurrent, answer, isLoadingMore, question]);

  const retry = useCallback(() => setAttempt((previous) => previous + 1), []);

  return {
    jobs: isCurrent ? answer.jobs : [],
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

/**
 * `value`, but only once it has stopped changing for `delay`.
 *
 * Without it every keystroke is a request, and they come back in whatever order
 * the network feels like — so the list can settle on the results for "seni"
 * after those for "senior".
 */
export function useDebounced<T>(value: T, delay: number): T {
  const [settled, setSettled] = useState(value);

  useEffect(() => {
    if (Object.is(settled, value)) return;
    const timer = setTimeout(() => setSettled(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay, settled]);

  return settled;
}
