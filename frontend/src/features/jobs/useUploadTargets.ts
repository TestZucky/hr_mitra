import { useEffect, useMemo, useState } from 'react';
import type { Job } from '@/types';
import { fetchJobs } from './api';

/**
 * The openings a CV sent from the jobs list can be matched to (T35, T36).
 *
 * **Its own request, not the list's page.** The jobs list is searched and paged
 * — narrowing it to "backend" must not quietly narrow where a CV can go. So
 * this asks once, unfiltered by search, and keeps the answer.
 *
 * **Actively recruiting only.** The server matches a CV to OPEN openings and
 * nothing else — not drafts, not paused, not closed or archived — so this asks
 * for exactly those, and the upload says there is nowhere to send CVs when
 * there are none rather than taking thirty that will all come back unmatched.
 */

/** One page, and a large one: this only has to answer "is there any". */
const LIMIT = 100;

export interface UploadTargets {
  jobs: Job[];
  /** True until the first answer, so the upload can say "loading" rather than
   * "nowhere to send CVs" — which is the wrong thing to say about an account
   * whose request has not come back. */
  isLoading: boolean;
}

export function useUploadTargets(): UploadTargets {
  const [jobs, setJobs] = useState<Job[] | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    fetchJobs({ status: 'OPEN', limit: LIMIT }, controller.signal)
      .then((page) => setJobs(page.items))
      .catch(() => {
        if (!controller.signal.aborted) setJobs([]);
      });

    return () => controller.abort();
  }, []);

  return useMemo(() => ({ jobs: jobs ?? [], isLoading: jobs === null }), [jobs]);
}
