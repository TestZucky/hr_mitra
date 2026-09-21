import { request } from '@/lib/api';
import type { User } from '@/types';

/**
 * The auth endpoints, typed.
 *
 * With the feature that owns them rather than in one file of every call the app
 * makes: a screen imports what it uses, and a feature can be read — or moved —
 * without a tour of the whole client.
 */

/** The backend's own `MIN_PASSWORD_LENGTH`. Here so the form can say so before
 * the first submit rather than after the server refuses. */
export const MIN_PASSWORD_LENGTH = 8;

/**
 * Register an HR.
 *
 * **202 whether or not an account was created, with no body.** Telling the
 * caller that an address is taken is telling them who has an account here, so
 * the answer is the same either way and the person finds out by email. Nothing
 * that calls this may claim an account was made.
 *
 * Rejects with 422 for a password or address the API will not take, and 429 when
 * the address has been tried too often.
 */
export async function register(name: string, email: string, password: string): Promise<void> {
  await request<void>('/auth/register', { method: 'POST', body: { name, email, password } });
}

/**
 * Confirm an address from the token in its link.
 *
 * Not authenticated: holding the link is the proof being collected. **Verifying
 * twice succeeds** — the API answers 204 for a link clicked again or prefetched
 * by a mail client, because neither is a mistake the person made.
 *
 * A token that is expired, forged or already used is one refusal with one
 * message, which is all the page can honestly say about it.
 */
export async function verifyEmail(token: string): Promise<void> {
  await request<void>('/auth/verify', { method: 'POST', body: { token } });
}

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

/**
 * Send the verification link again, to the address on the signed-in account.
 *
 * Takes no address: the session says whose link this is, so there is nothing to
 * mistype. **202 whether a link went out or the address was already
 * confirmed** — the screen has one answer to handle, and the two mean the same
 * thing to whoever is reading it.
 *
 * Rejects with 429 when it has been asked too often; `retryAfterSeconds` says
 * for how long.
 */
export async function resendVerification(): Promise<void> {
  await request<void>('/auth/resend-verification', { method: 'POST' });
}
