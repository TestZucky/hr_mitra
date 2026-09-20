import { createContext } from 'react';
import type { Job } from '@/types';

export interface JobsContextValue {
  jobs: Job[];
  addJob: (job: Job) => void;
  getJob: (jobId: string | undefined) => Job | undefined;
}

export const JobsContext = createContext<JobsContextValue | null>(null);
