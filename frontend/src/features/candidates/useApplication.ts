import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/lib/api';
import type { ApplicationDetail } from '@/types';
import { fetchApplication } from './api';

/**
 * One CV, kept current while a worker still has it.
 *
 * The question-and-answer shape every data hook here uses — a question, and an
 * answer that names the question it answers, so loading is what it means for
 * the two to disagree rather than a flag somebody has to remember to turn off.
 *
 * **It polls, for the same reason the list does.** An HR can open a candidate
 * while the CV is still being read, and a page that then sat on "Screening in
 * progress" until somebody reloaded would be worse than the list they clicked
 * through from. The rhythm is a deliberate copy of `useApplications` rather
 * than something shared: one row is not a hundred, and the two are free to
 * diverge — what they must not do is drift apart by accident, which is why the
 * numbers say what they are.
 */

/** As on the list: long enough not to hammer the API, short enough that a CV
 * being screened visibly lands. */
const POLL_MS = 4000;

/**
 * How many polls in a row may change nothing before the page stops asking.
 *
 * Thirty at four seconds is two minutes of a completely still row — long
 * enough for one slow CV, short enough that a worker that is down does not cost
 * a request every four seconds for the rest of the day.
 */
const MAX_STILL_POLLS = 30;

/** Nothing has finished with this CV, so it is worth asking again. */
function inFlight(application: ApplicationDetail): boolean {
  return application.status === 'UPLOADED' || application.status === 'PROCESSING';
}

export interface ApplicationState {
  application: ApplicationDetail | null;
  status: 'loading' | 'ready' | 'error';
  error: ApiError | null;
  /** The application is not the caller's, or never existed — the API does not
   * say which, deliberately. */
  isMissing: boolean;
  /** The CV is still being read, so the page is watching for the result. */
  watching: boolean;
  /** Watching stopped because nothing changed for a while, not because
   * anything finished. The page offers a refresh rather than going quiet. */
  gaveUp: boolean;
  refresh: () => void;
  /**
   * Install a candidate the server has just sent back.
   *
   * A decision answers with the whole application as it now stands, so the page
   * that made one needs no second request — and asking again would leave a
   * moment where the screen still shows the verdict the HR has just replaced.
   */
  apply: (application: ApplicationDetail) => void;
}

interface Answer {
  question: { applicationId: string; attempt: number };
  application: ApplicationDetail | null;
  error: ApiError | null;
}

export function useApplication(applicationId: string): ApplicationState {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [gaveUp, setGaveUp] = useState(false);

  const question = useMemo(() => ({ applicationId, attempt }), [applicationId, attempt]);
  const refresh = useCallback(() => {
    setGaveUp(false);
    setAttempt((previous) => previous + 1);
  }, []);
  // Under the current question, so it counts as the current answer and the
  // page does not flash back to "loading" after a decision.
  const apply = useCallback(
    (application: ApplicationDetail) => setAnswer({ question, application, error: null }),
    [question],
  );

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    // What the row looked like last time, so a poll that changes nothing can be
    // told from one that does. Local to the effect rather than state, since
    // writing it must not restart the loop that reads it.
    let lastSeen = '';
    let stillPolls = 0;

    const ask = () => {
      fetchApplication(question.applicationId, controller.signal)
        .then((application) => {
          setAnswer({ question, application, error: null });
          if (!inFlight(application)) return;

          // `updatedAt` moves on every write to the row, including the
          // worker's — so it is the whole of what a poll is watching for.
          const signature = `${application.status}:${application.updatedAt}`;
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
          // `refresh` is the way back. **What was already on screen stays**:
          // a CV the HR is reading is not worth throwing away because one poll
          // timed out, and the error is shown beside it rather than instead.
          setAnswer((previous) => ({
            question,
            application: previous?.application ?? null,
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
      // **The candidate stays on screen while the page asks again.** A refresh
      // is not a fresh page: blanking it would drop whatever the HR was told
      // to reload *for* — the conflict message that asked them to. Only a
      // different candidate starts from nothing, since showing the last one
      // under a new id would be showing the wrong person.
      application: answer?.question.applicationId === applicationId ? answer.application : null,
      status: 'loading',
      error: null,
      isMissing: false,
      watching: false,
      gaveUp: false,
      refresh,
      apply,
    };
  }
  return {
    application: answer.application,
    status: answer.error ? 'error' : 'ready',
    error: answer.error,
    // A 404 is not a failure to report as one: the candidate is simply not
    // there, and "try again" would ask the same question and get the same
    // answer.
    isMissing: answer.error?.status === 404,
    watching:
      !gaveUp &&
      answer.error === null &&
      answer.application !== null &&
      inFlight(answer.application),
    gaveUp,
    refresh,
    apply,
  };
}

function asApiError(cause: unknown): ApiError {
  return cause instanceof ApiError
    ? cause
    : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' });
}
