import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { jobs as initialJobs } from '@/mocks';
import type { Job } from '@/types';
import { JobsContext, type JobsContextValue } from './jobsContext';

/** In-memory job store seeded from fixtures. Swap for API-backed state with the backend. */
export function JobsProvider({ children }: { children: ReactNode }) {
  const [jobs, setJobs] = useState<Job[]>(initialJobs);

  const addJob = useCallback((job: Job) => setJobs((previous) => [...previous, job]), []);

  const value = useMemo<JobsContextValue>(
    () => ({ jobs, addJob, getJob: (jobId) => jobs.find((job) => job.id === jobId) }),
    [jobs, addJob],
  );

  return <JobsContext value={value}>{children}</JobsContext>;
}
