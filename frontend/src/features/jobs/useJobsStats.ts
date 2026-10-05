import { useEffect, useMemo, useState } from 'react';
import type { ApplicationStats } from '@/types';
import { fetchApplicationStats } from './api';

/** The same pace as the candidates list on an opening's own page. */
const POLL_MS = 4000;

/**
 * How many polls in a row may change no count before the cards stop asking.
 * Thirty at four seconds is two minutes of a still batch, the same patience
 * `useApplications` has: long enough for one slow CV, short enough that a dead
 * worker does not cost a request per opening every four seconds all day.
 */
const MAX_STILL_POLLS = 30;

/**
 * The candidate counts of several openings at once, for the cards on the jobs
 * list and the overview, one `GET /jobs/{id}/applications/stats` each, in
 * parallel.
 *
 * **A summary, so a failure is a gap and not an error**: an opening whose
 * counts did not arrive shows none, and its own page says what is wrong.
 * Keyed by job id; an id with no entry yet is still on its way.
 *
 * **Watched only after a batch is sent from the same screen.** `batches` is
 * bumped each time one lands. CVs sent without an opening are placed by the
 * worker one at a time, so the counts move across several cards for a while
 * after the upload itself has finished. Each bump fetches at once and then
 * polls until the counts have been still for a while. Without a batch the
 * counts are fetched once, as a screen nobody is sending CVs from does not
 * need watching.
 */
export function useJobsStats(
  jobIds: string[],
  batches = 0,
): Record<string, ApplicationStats | null> {
  // The ids as one string, so a new array holding the same openings is the
  // same question and asks nothing again.
  const key = jobIds.join(',');
  const question = useMemo(
    () => ({ key, ids: key ? key.split(',') : [], batches }),
    [key, batches],
  );
  // Keyed by the ids rather than the whole question, so the counts on screen
  // stay there while a new batch is asked about instead of blanking out.
  const [answer, setAnswer] = useState<{
    key: string;
    stats: Record<string, ApplicationStats | null>;
  } | null>(null);

  useEffect(() => {
    if (question.ids.length === 0) return;
    const controller = new AbortController();
    let timer: number | undefined;
    // What the counts looked like last time. Local to the effect rather than
    // state, since writing it must not restart the loop that reads it.
    let lastSeen = '';
    let stillPolls = 0;

    const ask = () => {
      Promise.all(
        question.ids.map((id) =>
          fetchApplicationStats(id, controller.signal)
            .then((stats) => [id, stats] as const)
            .catch(() => [id, null] as const),
        ),
      ).then((entries) => {
        if (controller.signal.aborted) return;
        setAnswer({ key: question.key, stats: Object.fromEntries(entries) });

        if (question.batches === 0) return;
        const signature = JSON.stringify(entries);
        stillPolls = signature === lastSeen ? stillPolls + 1 : 0;
        lastSeen = signature;
        if (stillPolls < MAX_STILL_POLLS) timer = window.setTimeout(ask, POLL_MS);
      });
    };

    ask();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [question]);

  return answer?.key === key ? answer.stats : {};
}
