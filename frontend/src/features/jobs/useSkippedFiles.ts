import { useEffect, useMemo, useState } from 'react';
import type { ApplicationSummary } from '@/types';
import { fetchApplications } from './api';

/** Enough to name every file of one upload, the most one may carry. */
const MOST = 100;

/**
 * The files sent to this opening that were not CVs (2026-10-05), a job
 * description or an offer letter, so the page can say they were skipped
 * rather than let them vanish.
 *
 * Asked again on `revision`, as the counts are, so a file the worker sets
 * aside shows up while the batch is still being screened. Empty while it is
 * being fetched and after it fails: a missing note is not worth an error.
 */
export function useSkippedFiles(jobId: string, revision: string): ApplicationSummary[] {
  const [skipped, setSkipped] = useState<ApplicationSummary[]>([]);
  const question = useMemo(() => ({ jobId, revision }), [jobId, revision]);

  useEffect(() => {
    const controller = new AbortController();
    fetchApplications(question.jobId, { status: 'NOT_A_CV', limit: MOST }, controller.signal)
      .then((page) => setSkipped(page.items))
      .catch(() => {
        if (controller.signal.aborted) return;
        setSkipped([]);
      });
    return () => controller.abort();
  }, [question]);

  return skipped;
}
