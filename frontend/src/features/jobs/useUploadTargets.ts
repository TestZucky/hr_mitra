import { useCallback, useEffect, useMemo, useState } from 'react';
import type { Job } from '@/types';
import { fetchJobs } from './api';

/**
 * The openings a CV can actually be sent to, for the picker beside the list.
 *
 * **Its own request, not the list's page.** The jobs list is searched and paged
 * — narrowing it to "backend" must not quietly narrow where a CV can go, and
 * the twentieth opening being on page two must not make it unreachable. So this
 * asks once, unfiltered, and keeps the answer.
 *
 * **Closed and archived openings are left out.** The API refuses CVs for both
 * (409), so offering them would be a dropdown entry whose only outcome is a
 * refusal. It is the same rule `applications/service.py` applies, and the cost
 * of it being in two places is that this list is a suggestion and the server is
 * the authority — which is the right way round.
 */

/** One page, and a large one: an HR with more than this many *live* openings is
 * not choosing from a dropdown anyway, and the alternative is paging a picker. */
const LIMIT = 100;

export interface UploadTargets {
  jobs: Job[];
  /** True until the first answer, so a picker can say "loading" rather than
   * "you have no openings" — which is the wrong thing to say about an account
   * whose request has not come back. */
  isLoading: boolean;
  /** Something new to send CVs to. Called after an opening is created, so the
   * picker does not need a reload to offer it. */
  refresh: () => void;
}

export function useUploadTargets(): UploadTargets {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    fetchJobs({ limit: LIMIT }, controller.signal)
      .then((page) => setJobs(page.items.filter(canTakeCvs)))
      // Silent, and empty rather than an error: the panel says there is
      // nowhere to send CVs, which is what the HR sees either way, and the
      // jobs list beside it reports its own failure loudly enough.
      .catch(() => {
        if (!controller.signal.aborted) setJobs([]);
      });

    return () => controller.abort();
  }, [attempt]);

  const refresh = useCallback(() => setAttempt((previous) => previous + 1), []);

  return useMemo(() => ({ jobs: jobs ?? [], isLoading: jobs === null, refresh }), [jobs, refresh]);
}

function canTakeCvs(job: Job): boolean {
  return job.status !== 'CLOSED' && job.archivedAt === null;
}
