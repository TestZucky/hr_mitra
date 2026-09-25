import { request } from '@/lib/api';
import type { AdminHrUser, AdminOverview } from '@/types';

/**
 * The whole product in numbers (T41). Rejects with `ApiError` 404 for anybody
 * who is not an owner — the API answers as it would for a page that does not
 * exist, on purpose.
 */
export function fetchOverview(signal?: AbortSignal): Promise<AdminOverview> {
  return request<AdminOverview>('/admin/overview', { signal });
}

export interface HrUserPage {
  items: AdminHrUser[];
  nextCursor: string | null;
}

/** Every HR, newest first, a page at a time. `cursor` is the last page's `nextCursor`. */
export function fetchHrUsers(cursor?: string, signal?: AbortSignal): Promise<HrUserPage> {
  const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : '';
  return request<HrUserPage>(`/admin/hr-users${query}`, { signal });
}
