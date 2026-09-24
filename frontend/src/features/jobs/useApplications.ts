import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError } from '@/lib/api';
import type { ApplicationSummary } from '@/types';
import { fetchApplications, type ApplicationQuery } from './api';

/**
 * The CVs sent to one opening: narrowed by the server, paged, and kept up to
 * date while any of them is still moving.
 *
 * The same question-and-answer shape as `useJobList` — a question, and an
 * answer that names the question it answers, so loading is what it means for
 * the two to disagree rather than a flag somebody has to remember to turn off
 * — with a poll on top, because screening happens on a worker and the rows
 * change without anybody touching the page.
 *
 * **Narrowing is the server's** (T20.1). Filtering the page the browser
 * already holds would be a filter that lies about everything past the first
 * page, and the counts above the list would disagree with it.
 *
 * **A cursor belongs to the filters it was issued under**, so changing one
 * starts again from no cursor and keeps nothing: old rows under a new filter
 * are results that do not match it.
 */

/** Long enough not to hammer the API, short enough that a batch being screened
 * visibly moves. The endpoint is three queries and carries no CV text, which is
 * what makes this affordable at all. */
const POLL_MS = 4000;

/**
 * How many polls in a row may change nothing before the page stops asking.
 * Thirty at four seconds is two minutes of a completely still list — long
 * enough for one slow CV, short enough that a dead worker does not cost a poll
 * every four seconds for the rest of the day. Any change resets it.
 */
const MAX_STILL_POLLS = 30;

/** One page, the same as the most one upload may carry, so a screen that has
 * just sent a batch sees all of it at once — and anything past it is
 * `loadMore` rather than a silent ceiling. */
const PAGE_SIZE = 100;

/** Long enough that a typed word is one request, short enough to feel immediate. */
export const SEARCH_DEBOUNCE_MS = 300;

/** A CV nothing has finished with, so the list is worth asking about again. */
function inFlight(application: ApplicationSummary): boolean {
  return application.status === 'UPLOADED' || application.status === 'PROCESSING';
}

/** What a poll is watching for. A list that looks identical twice is a list
 * nothing is happening to, whatever else is on the rows. */
function signatureOf(applications: ApplicationSummary[]): string {
  return applications.map((item) => `${item.id}:${item.status}:${item.decision ?? ''}`).join('|');
}

export interface ApplicationsState {
  applications: ApplicationSummary[];
  status: 'loading' | 'ready' | 'error';
  error: ApiError | null;
  /** The opening is not the caller's, or never existed. */
  isMissing: boolean;
  /** The server said there is another page. */
  hasMore: boolean;
  /** True while a *further* page is arriving, so the list stays on screen. */
  isLoadingMore: boolean;
  loadMore: () => void;
  /** Something is still being screened, so the list is being watched. */
  watching: boolean;
  /** Watching stopped because nothing changed for a while — not because
   * everything finished. The screen offers a refresh instead of going quiet. */
  gaveUp: boolean;
  /** Ask again now. Also what the upload card calls when CVs have landed. */
  refresh: () => void;
  /**
   * Changes whenever the rows do — a new CV, a status, a decision.
   *
   * What the counts above the list are refetched on. Without it they would
   * either be fetched once and go stale beside a list that updates itself, or
   * be fetched on every poll including the ones where nothing moved.
   */
  revision: string;
}

interface Question {
  jobId: string;
  filters: ApplicationQuery;
  /** Bumped by `refresh`, so the same question can be asked again. */
  attempt: number;
}

interface Answer {
  question: Question;
  applications: ApplicationSummary[];
  cursor: string | null;
  /** How many pages past the first are held. **Polling runs only at zero**:
   * a list somebody has paged through is one they are reading, and refetching
   * the first page under them would drop what they scrolled to. */
  extraPages: number;
  error: ApiError | null;
}

export function useApplications(jobId: string, filters: ApplicationQuery = {}): ApplicationsState {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [gaveUp, setGaveUp] = useState(false);

  const { decision, status: applicationStatus, search, sort, meetsBar } = filters;
  const debouncedSearch = useDebounced(search ?? '', SEARCH_DEBOUNCE_MS);
  // Rebuilt only when something in it actually changed, so a parent that
  // passes a fresh object on every render does not restart the poll.
  const question = useMemo<Question>(
    () => ({
      jobId,
      filters: {
        decision,
        status: applicationStatus,
        search: debouncedSearch || undefined,
        sort,
        meetsBar,
      },
      attempt,
    }),
    [jobId, decision, applicationStatus, debouncedSearch, sort, meetsBar, attempt],
  );

  const refresh = useCallback(() => {
    setGaveUp(false);
    setAttempt((previous) => previous + 1);
  }, []);

  // Read by the poll so that paging stops it, without paging having to reach
  // into the loop or the loop having to restart when a page is added.
  const extraPages = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    // What the list looked like last time. Local to the effect rather than
    // state, since writing it must not restart the loop that reads it.
    let lastSeen = '';
    let stillPolls = 0;
    extraPages.current = 0;

    const ask = () => {
      fetchApplications(
        question.jobId,
        { ...question.filters, limit: PAGE_SIZE },
        controller.signal,
      )
        .then((page) => {
          // **The moment a further page is held, the loop is over.** This
          // answer is the first page only, so applying it would take away
          // whatever the HR had just paged to. A list somebody is paging
          // through is one they are reading, not one they are watching, and
          // the note beside it offers a refresh.
          if (extraPages.current > 0) return;

          setAnswer({
            question,
            applications: page.items,
            cursor: page.nextCursor,
            extraPages: 0,
            error: null,
          });

          if (!page.items.some(inFlight)) return;

          const signature = signatureOf(page.items);
          stillPolls = signature === lastSeen ? stillPolls + 1 : 0;
          lastSeen = signature;

          if (stillPolls >= MAX_STILL_POLLS) {
            setGaveUp(true);
            return;
          }
          timer = window.setTimeout(ask, POLL_MS);
        })
        .catch((cause: unknown) => {
          if (controller.signal.aborted) return;
          // A failed poll stops the loop rather than retrying into a wall, and
          // `refresh` is the way back. **What was already on screen stays**: a
          // list of ninety CVs is not worth throwing away because one poll
          // timed out, and the error is shown beside it rather than instead.
          setAnswer((previous) => ({
            question,
            applications: previous?.applications ?? [],
            cursor: previous?.cursor ?? null,
            extraPages: previous?.extraPages ?? 0,
            error: asApiError(cause),
          }));
        });
    };

    ask();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [question]);

  const isCurrent = answer !== null && answer.question === question;

  const loadMore = useCallback(() => {
    if (!isCurrent || answer.cursor === null || isLoadingMore) return;
    setIsLoadingMore(true);
    // Before the request, not after it: the poll must not fire a refetch that
    // would land on top of the page now being asked for.
    extraPages.current += 1;

    fetchApplications(question.jobId, {
      ...question.filters,
      limit: PAGE_SIZE,
      cursor: answer.cursor,
    })
      .then((page) => {
        setAnswer((previous) =>
          // Only if the question has not moved on underneath this: a page that
          // arrives after a filter changed belongs to a list nobody is looking
          // at.
          previous?.question !== question
            ? previous
            : {
                ...previous,
                applications: [...previous.applications, ...page.items],
                cursor: page.nextCursor,
                extraPages: previous.extraPages + 1,
              },
        );
      })
      .catch((cause: unknown) => {
        // The rows already on screen stay. Failing to fetch page three is no
        // reason to take pages one and two away.
        setAnswer((previous) =>
          previous?.question !== question ? previous : { ...previous, error: asApiError(cause) },
        );
      })
      .finally(() => setIsLoadingMore(false));
  }, [isCurrent, answer, isLoadingMore, question]);

  if (!isCurrent) {
    return {
      applications: [],
      status: 'loading',
      error: null,
      isMissing: false,
      hasMore: false,
      isLoadingMore: false,
      loadMore,
      watching: false,
      gaveUp: false,
      refresh,
      revision: '',
    };
  }
  return {
    applications: answer.applications,
    revision: signatureOf(answer.applications),
    status: answer.error ? 'error' : 'ready',
    error: answer.error,
    isMissing: answer.error?.status === 404,
    hasMore: answer.cursor !== null,
    isLoadingMore,
    loadMore,
    watching:
      !gaveUp &&
      answer.error === null &&
      answer.extraPages === 0 &&
      answer.applications.some(inFlight),
    gaveUp,
    refresh,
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
function useDebounced<T>(value: T, delay: number): T {
  const [settled, setSettled] = useState(value);

  useEffect(() => {
    if (Object.is(settled, value)) return;
    const timer = setTimeout(() => setSettled(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay, settled]);

  return settled;
}
