import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { jobs as initialJobs } from '@/mocks';
import type { Job } from '@/types';
import { JobsContext, type JobsContextValue } from './jobsContext';

/**
 * **On its way out.** The jobs list and the job detail page read from the API
 * now; what is left here serves the create form (T09a.4 replaces it) and the
 * candidate and calls screens, which have no API behind them yet.
 *
 * Until then a job created in the form is remembered here and nowhere else — it
 * will not appear in the list, because the list asks the server.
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
