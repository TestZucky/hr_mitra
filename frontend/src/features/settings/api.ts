import { request } from '@/lib/api';
import type { AuditCategory, AuditEntry } from '@/types';

/** One page of the caller's history, and how to ask for the next. */
export interface AuditPage {
  items: AuditEntry[];
  /** `null` on the last page — the only thing a client needs to know to stop. */
  nextCursor: number | null;
}

export interface AuditQuery {
  limit?: number;
  /** `nextCursor` from the page before. A cursor belongs to the filters it was
   * issued under, so changing one starts again from none. */
  cursor?: number;
  category?: AuditCategory;
  /** ISO date-time, inclusive. The API's `until` is exclusive, so a range can
   * be built from two of these without an entry falling in both. */
  since?: string;
}

/**
 * What this account has done, newest first.
 *
 * Scoped to the caller by the server — there is no parameter that could ask for
 * anybody else's, which is the whole shape of this endpoint (T20a.2).
 */
export function fetchAuditLog(query: AuditQuery = {}, signal?: AbortSignal): Promise<AuditPage> {
  const params = new URLSearchParams();
  if (query.limit !== undefined) params.set('limit', String(query.limit));
  if (query.cursor !== undefined) params.set('cursor', String(query.cursor));
  if (query.category) params.set('category', query.category);
  if (query.since) params.set('since', query.since);

  const queryString = params.toString();
  return request<AuditPage>(`/audit-logs${queryString ? `?${queryString}` : ''}`, { signal });
}
