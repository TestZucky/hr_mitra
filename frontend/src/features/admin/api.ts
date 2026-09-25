import { request } from '@/lib/api';
import type { AdminHrUser, AdminOverview, QueueNow, QueueTaskRun, TaskState } from '@/types';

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

/**
 * The queue this moment and each task's last 24 hours (T42). Rejects with
 * `ApiError` 503 when Redis cannot be read — never zeros, which would say the
 * queue is empty.
 */
export function fetchQueueNow(signal?: AbortSignal): Promise<QueueNow> {
  return request<QueueNow>('/admin/queue/now', { signal });
}

export interface QueueTaskQuery {
  task?: string;
  state?: TaskState;
  cursor?: string;
}

export interface QueueTaskPage {
  items: QueueTaskRun[];
  nextCursor: number | null;
}

/** Every task, newest first, narrowed by task and state. */
export function fetchQueueTasks(
  query: QueueTaskQuery = {},
  signal?: AbortSignal,
): Promise<QueueTaskPage> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value) params.set(key, value);
  }
  const queryString = params.toString();
  return request<QueueTaskPage>(`/admin/queue/tasks${queryString ? `?${queryString}` : ''}`, {
    signal,
  });
}
