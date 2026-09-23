import { createContext } from 'react';

export interface JobPresence {
  /** `false` until the answer is in, so the shell never flashes an enabled
   * Candidates link at somebody who has no openings — the wrong guess in that
   * direction is a link that does nothing. */
  hasJobs: boolean;
  /** What a screen that has just found out tells the shell: the jobs list
   * already knows, and creating an opening settles it without a request. */
  report: (hasJobs: boolean) => void;
}

export const JobPresenceContext = createContext<JobPresence>({
  hasJobs: false,
  report: () => {},
});
