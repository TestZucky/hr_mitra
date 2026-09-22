import { useEffect, useMemo, useState } from 'react';
import type { ApplicationStats } from '@/types';
import { fetchApplicationStats } from './api';

/**
 * The counts above the candidate list, from the API (T20.1).
 *
 * **They used to be counted in the browser** from one page of a hundred
 * (T14.4), which was true only because the free allowance is a quarter of that.
 * A list showing twenty rows and a total of four hundred was a contradiction
 * waiting for the first HR with a real pipeline.
 *
 * Deliberately **not** narrowed by the filters: these are what the filters get
 * chosen from, and a count that shrank as you narrowed would be the size of
 * the page already on screen.
 *
 * `null` while it is being fetched and after it fails. The tiles are a summary
 * of a list that is on screen anyway — a failure there is worth showing
 * nothing rather than an error the HR cannot act on, and the list below says
 * what is wrong if something is.
 */
export function useApplicationStats(jobId: string, revision: string): ApplicationStats | null {
  const [stats, setStats] = useState<ApplicationStats | null>(null);
  // `revision` changes when the rows do, which is exactly when these numbers
  // can have moved — so they keep step with a list that updates itself, and
  // cost nothing on a poll where nothing happened.
  const question = useMemo(() => ({ jobId, revision }), [jobId, revision]);

  useEffect(() => {
    const controller = new AbortController();
    fetchApplicationStats(question.jobId, controller.signal)
      .then(setStats)
      .catch(() => {
        if (controller.signal.aborted) return;
        setStats(null);
      });
    return () => controller.abort();
  }, [question]);

  return stats;
}
