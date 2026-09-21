import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { jobs as initialJobs } from '@/mocks';
import type { Job } from '@/types';
import { JobsContext, type JobsContextValue } from './jobsContext';

/**
 * **On its way out.** The list reads from the API now (T09a.3b); what is left
 * here serves the two screens that have not moved yet — `getJob` for the detail
 * page (T09a.3c) and `addJob` for the create form (T09a.4). It goes when the
 * second of those lands.
 *
 * Which means these fixtures are no longer what the list shows: a job created
 * here appears on the detail page and nowhere else until then.
 */
export function JobsProvider({ children }: { children: ReactNode }) {
  const [jobs, setJobs] = useState<Job[]>(initialJobs);

  const addJob = useCallback((job: Job) => setJobs((previous) => [...previous, job]), []);

  const value = useMemo<JobsContextValue>(
    () => ({ jobs, addJob, getJob: (jobId) => jobs.find((job) => job.id === jobId) }),
    [jobs, addJob],
  );

  return <JobsContext value={value}>{children}</JobsContext>;
}
