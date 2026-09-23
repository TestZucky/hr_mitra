import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { hasAnyJob } from './api';
import { JobPresenceContext } from './jobPresenceContext';

/**
 * Whether this HR has any openings — the one fact the shell needs and cannot
 * get from the page it is wrapping.
 *
 * **Why a provider and not a hook in the sidebar.** The sidebar outlives every
 * route, so a hook there would answer once and then be wrong the moment
 * somebody creates their first opening. The screens that find out tell it:
 * the jobs list already has the answer in the page it fetched, and creating an
 * opening settles it without asking anybody. The request on mount is only for
 * the case where neither has happened yet — landing straight on a candidate
 * page from a bookmark — and it asks for one row.
 */
export function JobPresenceProvider({ children }: { children: ReactNode }) {
  const [hasJobs, setHasJobs] = useState(false);

  useEffect(() => {
    const controller = new AbortController();

    hasAnyJob(controller.signal)
      .then(setHasJobs)
      // Silent. This decides whether one nav item is clickable; a person who
      // has openings and a network that hiccuped sees Candidates disabled for
      // a moment, and the jobs list will put it right as soon as it loads.
      .catch(() => {});

    return () => controller.abort();
  }, []);

  const report = useCallback((found: boolean) => setHasJobs(found), []);
  const value = useMemo(() => ({ hasJobs, report }), [hasJobs, report]);

  return <JobPresenceContext value={value}>{children}</JobPresenceContext>;
}
