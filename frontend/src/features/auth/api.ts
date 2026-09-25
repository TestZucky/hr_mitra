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
 * What a new password must have, in the words the signup form shows.
 *
 * **Fetched, not written out here.** The rules are enforced in
 * `hr_users/passwords.py`, and a checklist typed out in the client is a second
 * copy that drifts the first time one of them changes — somebody would be
 * ticking off a rule the server had stopped applying, or failing one it had
 * added. This asks.
 *
 * Unauthenticated, because it is needed on the signup page before anybody has
 * an account.
 */
export function fetchPasswordRules(signal?: AbortSignal): Promise<{ rules: string[] }> {
  return request<{ rules: string[] }>('/auth/password-rules', { signal });
}

/**
 * Register an HR.
 *
 * **202 whether or not an account was created, with no body.** Telling the
 * caller that an address is taken is telling them who has an account here, so
 * the answer is the same either way and the person finds out by email. Nothing
 * that calls this may claim an account was made.
 *
 * Rejects with 422 for a password or address the API will not take — the
 * password's message names every rule it failed, not the first — and 429 when
 * the address has been tried too often.
 */
export async function register(details: Registration): Promise<void> {
  await request<void>('/auth/register', { method: 'POST', body: details });
}

/** What `POST /auth/register` accepts. `companyName` is left out entirely when
 * it was not filled in — the API reads a blank string as an answer. */
export interface Registration {
  name: string;
  email: string;
  password: string;
  companyName?: string;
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
 * What a right password leads to: a session, or — for an owner (T41a, D22) —
 * an emailed code to type first, answered with this `challengeId`.
 */
export type SignInOutcome = { codeRequired: false } | { codeRequired: true; challengeId: string };

/**
 * Exchange credentials for a session cookie — or, for an owner, for a
 * challenge: a 202 whose code has been emailed, and no cookie yet.
 *
 * Nothing comes back. The cookie *is* the result, and it is `HttpOnly`, so the
 * only way to learn who is now signed in is to ask — which is what
 * `fetchCurrentUser` is for.
 *
 * Rejects with `ApiError`: 401 for a refusal, **403 `EMAIL_NOT_VERIFIED` when
 * the password was right but the address has never been confirmed** (T06.4c),
 * and 429 when the address has made too many attempts. The 403 is the only one
 * of those that names a way forward, which is why it is worth telling apart.
 */
export async function signIn(email: string, password: string): Promise<SignInOutcome> {
  const challenge = await request<{ challengeId: string } | undefined>('/auth/login', {
    method: 'POST',
    body: { email, password },
  });
  return challenge
    ? { codeRequired: true, challengeId: challenge.challengeId }
    : { codeRequired: false };
}

/**
 * The second half of an owner's sign-in (D22): the emailed code opens the
 * session. Rejects with `ApiError` 401 for a code that is wrong, expired or
 * already used — one answer — and 429 after too many tries from this address.
 */
export async function completeSignIn(challengeId: string, code: string): Promise<void> {
  await request<void>('/auth/login/code', { method: 'POST', body: { challengeId, code } });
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
 * Send the verification link again.
 *
 * With an `email` for somebody who has no session — which is everybody who
 * needs this, since sign-in is what refused them. Without one for a caller who
 * is signed in, where the session says whose link it is and there is nothing
 * to mistype.
 *
 * **202 whether a link went out, the address was already confirmed, or nobody
 * has it.** The screen has one answer to handle, and the alternative would be
 * a way to ask the API who has an account here.
 *
 * Rejects with 429 when it has been asked too often; `retryAfterSeconds` says
 * for how long.
 */
export async function resendVerification(email?: string): Promise<void> {
  await request<void>('/auth/resend-verification', {
    method: 'POST',
    ...(email ? { body: { email } } : {}),
  });
}
