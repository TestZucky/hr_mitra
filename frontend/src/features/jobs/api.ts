import { request } from '@/lib/api';
import type { Job, JobStatus } from '@/types';

/** One page of openings, and how to ask for the next. */
export interface JobPage {
  items: Job[];
  /** `null` on the last page — the only thing a client needs to know to stop. */
  nextCursor: string | null;
}

export interface JobQuery {
  status?: JobStatus;
  search?: string;
  /** `nextCursor` from the page before. */
  cursor?: string;
}

/**
 * The caller's openings, newest first.
 *
 * Keyset pagination, not offset: the cursor is the last id of the previous page
 * (T08.2b). A job created while somebody is reading cannot shunt the next page
 * along and make them see a row twice, or miss one — which is exactly what
 * `?page=2` does on a list that is being added to.
 */
export function fetchJobs(query: JobQuery = {}, signal?: AbortSignal): Promise<JobPage> {
  const params = new URLSearchParams();
  // Only what was asked for: an empty `search` is not the same request as no
  // search, and the API validates what it is given.
  if (query.status) params.set('status', query.status);
  if (query.search) params.set('search', query.search);
  if (query.cursor) params.set('cursor', query.cursor);

  const queryString = params.toString();
  return request<JobPage>(`/jobs${queryString ? `?${queryString}` : ''}`, { signal });
}

/**
 * One opening of the caller's.
 *
 * Rejects with `ApiError` and a 404 both for somebody else's job and for one
 * that never existed — the API answers the same either way on purpose, so that
 * guessing an id cannot be used to find out which ones are real.
 */
export function fetchJob(jobId: string, signal?: AbortSignal): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}`, { signal });
}
