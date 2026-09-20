import type { Call, Candidate, Job } from '@/types';

/** A call joined with the candidate and job it refers to. */
export interface CallWithRelations {
  call: Call;
  candidate: Candidate | undefined;
  job: Job | undefined;
}
