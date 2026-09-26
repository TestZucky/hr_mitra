import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/lib/api';
import { usePageTrail } from '@/lib/usePageTrail';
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
 * **Paged, not accumulated.** Previous / Next swap one page for another, so a
 * list of thousands is never thousands of rows on screen. **A cursor belongs
 * to the filters it was issued under**, so changing one starts again at page
 * one and keeps nothing: old rows under a new filter are results that do not
 * match it.
 *
 * **The poll watches whichever page is showing**, from that page's own cursor,
 * so a CV still being screened moves on page three as it does on page one.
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
 * just sent a batch sees all of it at once — and the poll, which watches the
 * page on screen, watches the whole batch. */
export const APPLICATIONS_PAGE_SIZE = 100;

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
  /** Zero-based page on screen. */
  page: number;
  hasPrevious: boolean;
  /** The server said there is another page. */
  hasNext: boolean;
  previous: () => void;
  next: () => void;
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
  /** Where the page on screen starts; `null` for the first. */
  cursor: string | null;
  /** Bumped by `refresh`, so the same question can be asked again. */
  attempt: number;
}

interface Answer {
  question: Question;
  applications: ApplicationSummary[];
  /** Where the page after this one starts; `null` on the last. */
  nextCursor: string | null;
  error: ApiError | null;
}

export function useApplications(jobId: string, filters: ApplicationQuery = {}): ApplicationsState {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [gaveUp, setGaveUp] = useState(false);

  const { decision, status: applicationStatus, search, sort } = filters;
  const debouncedSearch = useDebounced(search ?? '', SEARCH_DEBOUNCE_MS);
  // A refresh keeps the page; anything that changes the list starts it over.
  const trail = usePageTrail(
    JSON.stringify([jobId, decision, applicationStatus, debouncedSearch, sort]),
  );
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
      },
      cursor: trail.cursor,
      attempt,
    }),
    [jobId, decision, applicationStatus, debouncedSearch, sort, trail.cursor, attempt],
  );

  const refresh = useCallback(() => {
    setGaveUp(false);
    setAttempt((previous) => previous + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    // What the list looked like last time. Local to the effect rather than
    // state, since writing it must not restart the loop that reads it.
    let lastSeen = '';
    let stillPolls = 0;

    const ask = () => {
      fetchApplications(
        question.jobId,
        {
          ...question.filters,
          limit: APPLICATIONS_PAGE_SIZE,
          ...(question.cursor ? { cursor: question.cursor } : {}),
        },
        controller.signal,
      )
        .then((page) => {
          setAnswer({
            question,
            applications: page.items,
            nextCursor: page.nextCursor,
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
            nextCursor: previous?.nextCursor ?? null,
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

  const next = useCallback(() => {
    if (isCurrent && answer.nextCursor !== null) trail.next(answer.nextCursor);
  }, [isCurrent, answer, trail]);

  if (!isCurrent) {
    return {
      applications: [],
      status: 'loading',
      error: null,
      isMissing: false,
      page: trail.index,
      hasPrevious: trail.index > 0,
      hasNext: false,
      previous: trail.previous,
      next,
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
    page: trail.index,
    hasPrevious: trail.index > 0,
    hasNext: answer.nextCursor !== null,
    previous: trail.previous,
    next,
    watching: !gaveUp && answer.error === null && answer.applications.some(inFlight),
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
