import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/lib/api';
import type { ApplicationSummary } from '@/types';
import { fetchApplications } from './api';

/**
 * The CVs sent to one opening, kept up to date while any of them is still moving.
 *
 * The same question-and-answer shape as `useJob` — a question, and an answer
 * that names the question it answers, so loading is what it means for the two
 * to disagree rather than a flag somebody has to remember to turn off — with a
 * poll on top, because screening happens on a worker and the rows change
 * without anybody touching the page.
 *
 * **Polling stops.** It runs only while something is in flight, and it gives up
 * after a spell in which nothing changed at all: a worker that is down, or a
 * task nothing is registered to answer (which is every CV until T17), would
 * otherwise leave a tab asking the same question every few seconds until it is
 * closed. When it gives up it says so and offers a refresh, rather than
 * pretending the list is final.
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

/** One page. The free allowance is a fraction of this (D10), so a second page
 * is not something V1 produces — `hasMore` says so honestly rather than the
 * list quietly being a lie. Filters and real paging are T20. */
const PAGE_SIZE = 100;

/** A CV nothing has finished with, so the list is worth asking about again. */
function inFlight(application: ApplicationSummary): boolean {
  return application.status === 'UPLOADED' || application.status === 'PROCESSING';
}

export interface ApplicationsState {
  applications: ApplicationSummary[];
  status: 'loading' | 'ready' | 'error';
  error: ApiError | null;
  /** The opening is not the caller's, or never existed. */
  isMissing: boolean;
  /** There are more CVs than this page holds (T20 brings paging and filters). */
  hasMore: boolean;
  /** Something is still being screened, so the list is being watched. */
  watching: boolean;
  /** Watching stopped because nothing changed for a while — not because
   * everything finished. The screen offers a refresh instead of going quiet. */
  gaveUp: boolean;
  /** Ask again now. Also what the upload card calls when CVs have landed. */
  refresh: () => void;
}

interface Answer {
  question: { jobId: string; attempt: number };
  applications: ApplicationSummary[];
  hasMore: boolean;
  error: ApiError | null;
}

export function useApplications(jobId: string): ApplicationsState {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [gaveUp, setGaveUp] = useState(false);

  const question = useMemo(() => ({ jobId, attempt }), [jobId, attempt]);
  const refresh = useCallback(() => {
    setGaveUp(false);
    setAttempt((previous) => previous + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    // What the list looked like last time, so a poll that changes nothing can
    // be told from one that does. Local to the effect rather than state, since
    // writing it must not restart the loop that reads it.
    let lastSeen = '';
    let stillPolls = 0;

    const ask = () => {
      fetchApplications(question.jobId, { limit: PAGE_SIZE }, controller.signal)
        .then((page) => {
          setAnswer({
            question,
            applications: page.items,
            hasMore: page.nextCursor !== null,
            error: null,
          });

          if (!page.items.some(inFlight)) return;

          // Only what a poll is watching for. A list that looks identical twice
          // is a list nothing is happening to, whatever else is on the rows.
          const signature = page.items
            .map((item) => `${item.id}:${item.status}:${item.decision ?? ''}`)
            .join('|');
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
            hasMore: previous?.hasMore ?? false,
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
  if (!isCurrent) {
    return {
      applications: [],
      status: 'loading',
      error: null,
      isMissing: false,
      hasMore: false,
      watching: false,
      gaveUp: false,
      refresh,
    };
  }
  return {
    applications: answer.applications,
    status: answer.error ? 'error' : 'ready',
    error: answer.error,
    isMissing: answer.error?.status === 404,
    hasMore: answer.hasMore,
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
