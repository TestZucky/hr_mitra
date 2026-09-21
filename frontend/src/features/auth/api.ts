import { request } from '@/lib/api';
import type { User } from '@/types';

/**
 * The auth endpoints, typed.
 *
 * With the feature that owns them rather than in one file of every call the app
 * makes: a screen imports what it uses, and a feature can be read — or moved —
 * without a tour of the whole client.
 */

/**
 * Exchange credentials for a session cookie.
 *
 * Nothing comes back. The cookie *is* the result, and it is `HttpOnly`, so the
 * only way to learn who is now signed in is to ask — which is what
 * `fetchCurrentUser` is for.
 *
 * Rejects with `ApiError`: 401 for a refusal, 429 when the address has made too
 * many attempts.
 */
export async function signIn(email: string, password: string): Promise<void> {
  await request<void>('/auth/login', { method: 'POST', body: { email, password } });
}

/**
 * The signed-in HR, or `ApiError` with 401 when the cookie means nothing.
 *
 * Called on every page load: the session lives in a cookie the page cannot read,
 * so "am I still signed in?" is a question only the server can answer.
 */
export function fetchCurrentUser(signal?: AbortSignal): Promise<User> {
  return request<User>('/auth/me', { signal });
}

/**
 * End the session on the server and give the cookie back.
 *
 * A 204 whether or not the cookie meant anything, so this has no failure worth
 * reporting to the person signing out.
 */
export async function signOut(): Promise<void> {
  await request<void>('/auth/logout', { method: 'POST' });
}
