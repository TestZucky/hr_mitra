import { createContext } from 'react';
import type { Job } from '@/types';

/**
 * **The last of the in-memory store**, and shrinking.
 *
 * The jobs list and the job detail page both read from the API now. What still
 * holds this is the create form (`addJob`, until T09a.4) and the two screens
 * that have no API behind them at all — the candidate detail page and the calls
 * page, which look a job up to show the role a candidate applied for. Those go
 * when their own features arrive (T14, E4), and this file goes with the last of
 * them.
 */
export interface JobsContextValue {
  jobs: Job[];
  addJob: (job: Job) => void;
  getJob: (jobId: string | undefined) => Job | undefined;
}

export const JobsContext = createContext<JobsContextValue | null>(null);
