import { request } from '@/lib/api';
import type { User } from '@/types';

/** What an HR may change about themselves. A field left out is left alone;
 * `companyName: null` clears it, which is how somebody says they no longer have
 * one. The email is not here — it is the login, and moving it would have to
 * prove the new address first. */
export interface ProfileChanges {
  name?: string;
  companyName?: string | null;
}

/**
 * Save the signed-in HR's own name and company.
 *
 * Answers with the whole profile, the same shape `GET /auth/me` sends, so the
 * shell can redraw the name from the reply rather than asking again.
 *
 * Rejects with `ApiError`: 422 carrying `fieldErrors` for a name that was
 * emptied, and 401 when the session has gone — which the client handles in one
 * place, so this screen does not.
 */
export function updateProfile(changes: ProfileChanges): Promise<User> {
  return request<User>('/auth/me', { method: 'PATCH', body: changes });
}
