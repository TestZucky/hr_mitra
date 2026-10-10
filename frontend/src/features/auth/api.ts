import { request } from '@/lib/api';
import type { User } from '@/types';

/**
 * The auth endpoints, typed.
 *
 * With the feature that owns them rather than in one file of every call the app
 * makes: a screen imports what it uses, and a feature can be read, or moved,
 * without a tour of the whole client.
 */

/**
 * What a new password must have, in the words the signup form shows.
 *
 * **Fetched, not written out here.** The rules are enforced in
 * `hr_users/passwords.py`, and a checklist typed out in the client is a second
 * copy that drifts the first time one of them changes, somebody would be
 * ticking off a rule the server had stopped applying, or failing one it had
 * added. This asks.
 *
 * Unauthenticated, because it is needed on the signup page before anybody has
 * an account.
 */
export function fetchPasswordRules(signal?: AbortSignal): Promise<{ rules: string[] }> {
  return request<{ rules: string[] }>('/auth/password-rules', { signal });
}

/** One country the signup form offers, and whether the app works there yet. */
export interface CountryOption {
  code: string;
  name: string;
  offered: boolean;
}

/**
 * Every country an HR can say they are in, by name. Fetched for the same
 * reason as the password rules: the list the form shows and the one the server
 * checks are one list. Unauthenticated, it is on the signup page.
 */
export function fetchCountries(signal?: AbortSignal): Promise<{ countries: CountryOption[] }> {
  return request<{ countries: CountryOption[] }>('/auth/countries', { signal });
}

/**
 * Start signing up: a code goes to the address, or, if it already has an
 * account, a note telling its owner so.
 *
 * **No account exists until the code comes back** to `verifyEmail`, with the
 * password, so only whoever reads the address can set it (D4, revised
 * 2026-09-27). 202 with no body either way: telling the caller that an address
 * is taken is telling them who has an account here.
 *
 * Rejects with 422 for a password or address the API will not take, the
 * password's message names every rule it failed, not the first, and 429 when
 * the address has been tried too often.
 */
export async function register(details: Registration): Promise<void> {
  await request<void>('/auth/register', { method: 'POST', body: details });
}

/** What `POST /auth/register` accepts. `companyName` is left out entirely when
 * it was not filled in, the API reads a blank string as an answer. */
export interface Registration {
  name: string;
  email: string;
  password: string;
  companyName?: string;
  /** ISO 3166 code: any country, so we see where interest comes from. */
  country: string;
  /** Turnstile's proof that a browser is asking; see `useHumanCheck`. */
  turnstileToken?: string;
}

/**
 * What goes with a confirmation code: the password the account is made with,
 * and, from the signup form, the name, company and country.
 */
export interface AccountDetails {
  password: string;
  name?: string;
  companyName?: string;
  country?: string;
}

/**
 * Confirm an address with the six-digit code emailed to it, which is what
 * makes the account, with `details` (D4, revised 2026-09-27).
 *
 * Not authenticated: having the code is the proof being collected. Rejects
 * with `ApiError` **422 `INVALID_CODE`** for every way of failing, wrong,
 * expired, used, or an address nobody has, in one message, and 429 after too
 * many wrong codes from this address.
 */
export async function verifyEmail(
  email: string,
  code: string,
  details: AccountDetails,
): Promise<void> {
  await request<void>('/auth/verify', { method: 'POST', body: { email, code, ...details } });
}

/**
 * What a right password leads to: a session, or an emailed code to type
 * first, answered with this `challengeId`: for an owner every time (T41a,
 * D22), and for anybody on a browser not yet remembered. `canRemember` is
 * false for an owner, so the code screen offers no "Remember this device".
 */
export type SignInOutcome =
  { codeRequired: false } | { codeRequired: true; challengeId: string; canRemember: boolean };

/**
 * Exchange credentials for a session cookie, or for a challenge: a 202 whose
 * code has been emailed, and no cookie yet.
 *
 * Nothing comes back. The cookie *is* the result, and it is `HttpOnly`, so the
 * only way to learn who is now signed in is to ask, which is what
 * `fetchCurrentUser` is for.
 *
 * Rejects with `ApiError`: 401 for a refusal, **403 `EMAIL_NOT_VERIFIED` when
 * the password was right but the address has never been confirmed** (T06.4c),
 * and 429 when the address has made too many attempts. The 403 is the only one
 * of those that names a way forward, which is why it is worth telling apart.
 */
export async function signIn(email: string, password: string): Promise<SignInOutcome> {
  const challenge = await request<{ challengeId: string; canRemember: boolean } | undefined>(
    '/auth/login',
    { method: 'POST', body: { email, password } },
  );
  return challenge
    ? { codeRequired: true, challengeId: challenge.challengeId, canRemember: challenge.canRemember }
    : { codeRequired: false };
}

/**
 * The second half of a sign-in that took a code (D22): the emailed code opens
 * the session, and `remember` trusts this browser for 30 days so the next
 * sign-in here needs only the password. Rejects with `ApiError` 401 for a
 * code that is wrong, expired or already used, one answer, and 429 after too
 * many tries from this address.
 */
export async function completeSignIn(
  challengeId: string,
  code: string,
  remember: boolean,
): Promise<void> {
  await request<void>('/auth/login/code', {
    method: 'POST',
    body: { challengeId, code, remember },
  });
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
 * The signed-in HR, or `null` when nobody is: what the app asks on load.
 *
 * `GET /auth/session` rather than `/auth/me`, because a visitor on the landing
 * page who has never signed in is not a 401 and should not be a red line in the
 * network tab on every public page.
 */
export async function fetchSession(signal?: AbortSignal): Promise<User | null> {
  const session = await request<{ user: User | null }>('/auth/session', { signal });
  return session.user;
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
 * Send a new confirmation code, replacing the old one.
 *
 * With an `email` for somebody who has no session, which is everybody who
 * needs this. Without one for a caller who is signed in, where the session
 * says whose code it is and there is nothing to mistype.
 *
 * **202 whether a code went out, the address was already confirmed, or nobody
 * has it.** The screen has one answer to handle, and the alternative would be
 * a way to ask the API who has an account here.
 *
 * Rejects with 429 when it has been asked too often; `retryAfterSeconds` says
 * for how long.
 */
export async function resendVerification(email?: string, turnstileToken?: string): Promise<void> {
  await request<void>('/auth/resend-verification', {
    method: 'POST',
    ...(email ? { body: { email, turnstileToken } } : {}),
  });
}

/**
 * "Forgot password?": email a six-digit reset code to this address.
 *
 * **202 for every address**, whether or not it has an account, so this cannot
 * be used to ask who has one. Rejects with 429 when asked too often.
 */
export async function requestPasswordReset(email: string, turnstileToken?: string): Promise<void> {
  await request<void>('/auth/password-reset', { method: 'POST', body: { email, turnstileToken } });
}

/**
 * Set a new password with the emailed reset code. The account is signed out
 * everywhere, and no session is opened: sign in with the new password next.
 *
 * Rejects with `ApiError` 422 `INVALID_CODE` for every way the code can fail,
 * 422 with a `password` field error for one that breaks the rules, and 429
 * after too many wrong codes.
 */
export async function resetPassword(email: string, code: string, password: string): Promise<void> {
  await request<void>('/auth/password-reset/confirm', {
    method: 'POST',
    body: { email, code, password },
  });
}
