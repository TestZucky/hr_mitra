import { request } from '@/lib/api';
import type { FreePlan } from '@/types';

/** How many CVs, openings and AI phone screens the HR has used, of how many
 * the free plan allows. */
export function fetchFreePlan(signal?: AbortSignal): Promise<FreePlan> {
  return request<FreePlan>('/free-plan', { signal });
}
