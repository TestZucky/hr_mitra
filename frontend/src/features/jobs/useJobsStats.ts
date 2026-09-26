import { useEffect, useMemo, useState } from 'react';
import type { ApplicationStats } from '@/types';
import { fetchApplicationStats } from './api';

/**
 * The candidate counts of several openings at once, for the cards on the jobs
 * list and the overview — one `GET /jobs/{id}/applications/stats` each, in
 * parallel.
 *
 * **A summary, so a failure is a gap and not an error**: an opening whose
 * counts did not arrive shows none, and its own page says what is wrong.
 * Keyed by job id; an id with no entry yet is still on its way.
 */
export function useJobsStats(jobIds: string[]): Record<string, ApplicationStats | null> {
  // The ids as one string, so a new array holding the same openings is the
  // same question and asks nothing again.
  const key = jobIds.join(',');
  const question = useMemo(() => ({ ids: key ? key.split(',') : [] }), [key]);
  const [answer, setAnswer] = useState<{
    question: typeof question;
    stats: Record<string, ApplicationStats | null>;
  } | null>(null);

  useEffect(() => {
    if (question.ids.length === 0) return;
    const controller = new AbortController();
    Promise.all(
      question.ids.map((id) =>
        fetchApplicationStats(id, controller.signal)
          .then((stats) => [id, stats] as const)
          .catch(() => [id, null] as const),
      ),
    ).then((entries) => {
      if (controller.signal.aborted) return;
      setAnswer({ question, stats: Object.fromEntries(entries) });
    });
    return () => controller.abort();
  }, [question]);

  return answer?.question === question ? answer.stats : {};
}
