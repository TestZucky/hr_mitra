import { useEffect, useMemo, useState } from 'react';
import type { CandidateSummary } from '@/types';
import { fetchCandidates } from './api';

/** Enough to name every file of one upload, the most one may carry. */
const MOST = 100;

/**
 * The files that were not CVs (2026-10-05) under the list's opening filter:
 * every one, one opening's, or, under "Didn't match any opening", the ones
 * sent from the jobs page, which have no opening page to be named on.
 *
 * Asked again on `revision`, which changes with the rows. Empty while it is
 * being fetched and after it fails: a missing note is not worth an error.
 */
export function useSkippedCandidates(
  opening: string | undefined,
  revision: string,
): CandidateSummary[] {
  const [skipped, setSkipped] = useState<CandidateSummary[]>([]);
  const question = useMemo(() => ({ opening, revision }), [opening, revision]);

  useEffect(() => {
    const controller = new AbortController();
    fetchCandidates(
      { opening: question.opening, status: 'NOT_A_CV', limit: MOST },
      controller.signal,
    )
      .then((page) => setSkipped(page.items))
      .catch(() => {
        if (controller.signal.aborted) return;
        setSkipped([]);
      });
    return () => controller.abort();
  }, [question]);

  return skipped;
}
