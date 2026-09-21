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
