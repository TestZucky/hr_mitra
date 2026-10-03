import { request } from '@/lib/api';
import type { Totals, User } from '@/types';

/** What an HR may change about themselves. A field left out is left alone;
 * `companyName: null` clears it, which is how somebody says they no longer have
 * one. The email is not here, it is the login, and moving it would have to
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
 * emptied, and 401 when the session has gone, which the client handles in one
 * place, so this screen does not.
 */
export function updateProfile(changes: ProfileChanges): Promise<User> {
  return request<User>('/auth/me', { method: 'PATCH', body: changes });
}

/**
 * Change the signed-in HR's password. Every other session is signed out; this
 * one stays.
 *
 * Rejects with `ApiError` 422 carrying a `currentPassword` field error when
 * the current password is wrong, or a `newPassword` one for a new password
 * that breaks the rules.
 */
export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  await request<void>('/auth/password', {
    method: 'POST',
    body: { currentPassword, newPassword },
  });
}

/** Everything the signed-in HR has done here, for the profile's numbers. */
export function fetchTotals(signal?: AbortSignal): Promise<Totals> {
  return request<Totals>('/applications/totals', { signal });
}
