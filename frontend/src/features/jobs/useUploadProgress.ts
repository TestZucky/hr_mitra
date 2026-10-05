import { useEffect, useMemo, useState } from 'react';
import { fetchUploadProgress, type UploadProgress } from './api';

/** The same pace as the candidate list on an opening's own page. */
const POLL_MS = 4000;

/** How many polls in a row may change nothing before the card stops asking:
 * two minutes, the same patience as `useApplications`. */
const MAX_STILL_POLLS = 30;

export interface UploadProgressState {
  /** How many of the batch the server knows about. */
  total: number;
  done: number;
  /** Every CV has been read, screened, or found unreadable. */
  finished: boolean;
  /** Nothing moved for a while, so the card stopped asking. The work carries
   * on in the background; only the watching is over. */
  gaveUp: boolean;
}

/**
 * How far the CVs a card has just sent have got, watched until every one of
 * them is done.
 *
 * `null` until the first answer, and with no ids at all. A failed poll keeps
 * the last answer and stops, as giving up does: the counts on screen are
 * still true, only no longer moving.
 */
export function useUploadProgress(applicationIds: string[]): UploadProgressState | null {
  const key = applicationIds.join(',');
  const question = useMemo(() => ({ key, ids: key ? key.split(',') : [] }), [key]);
  const [answer, setAnswer] = useState<{
    key: string;
    progress: UploadProgress;
    gaveUp: boolean;
  } | null>(null);

  useEffect(() => {
    if (question.ids.length === 0) return;
    const controller = new AbortController();
    let timer: number | undefined;
    let lastSeen = -1;
    let stillPolls = 0;

    const ask = () => {
      fetchUploadProgress(question.ids, controller.signal)
        .then((progress) => {
          if (controller.signal.aborted) return;
          stillPolls = progress.done === lastSeen ? stillPolls + 1 : 0;
          lastSeen = progress.done;
          const gaveUp = stillPolls >= MAX_STILL_POLLS;
          setAnswer({ key: question.key, progress, gaveUp });
          if (progress.done < progress.total && !gaveUp) timer = window.setTimeout(ask, POLL_MS);
        })
        .catch(() => {
          if (controller.signal.aborted) return;
          setAnswer((previous) =>
            previous?.key === question.key ? { ...previous, gaveUp: true } : previous,
          );
        });
    };

    ask();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [question]);

  if (answer === null || answer.key !== key) return null;
  const { total, done } = answer.progress;
  const finished = done >= total;
  return { total, done, finished, gaveUp: !finished && answer.gaveUp };
}
