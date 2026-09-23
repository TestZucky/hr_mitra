import type { AuditCategory } from '@/types';

/**
 * What each recorded action says to the person who did it.
 *
 * **The API's vocabulary is `application.cv_downloaded`; a person reads "You
 * downloaded a CV".** The translation belongs here rather than on the server
 * for the same reason every other label does: the action string is a contract
 * other clients match on, and rewording it to read nicely would break them.
 *
 * **Copied from the services that write them**, like the upload limits in
 * `jobs/constants.ts` — `auth/service.py`, `jobs/service.py`,
 * `applications/service.py` and `auth/lockout.py`. The cost is two places to
 * change; the alternative is an endpoint whose only job is to send twenty
 * sentences that never vary per account.
 *
 * Written in the first person because this is the reader's own history, not a
 * report about somebody else. The three that are **not** first person are the
 * ones that may not have been the reader at all — and those are the entries
 * this page exists for.
 */
export const ACTION_SENTENCES: Record<string, string> = {
  'auth.signed_up': 'You created this account',
  'auth.verified': 'You confirmed your email address',
  'auth.verification_resent': 'You asked for the confirmation email again',
  'auth.signed_in': 'You signed in',
  'auth.signed_out': 'You signed out',
  // Not "you": a refused sign-in is the event that might not have been.
  'auth.sign_in_failed': 'A sign-in was refused',
  'auth.locked_out': 'Sign-in was locked after repeated failures',
  'auth.signup_duplicate': 'Somebody tried to sign up with your email address',

  'job.created': 'You created an opening',
  'job.updated': 'You edited an opening',
  'job.published': 'You opened it for applications',
  'job.closed': 'You closed an opening',
  'job.archived': 'You archived an opening',
  'job.restored': 'You restored an archived opening',
  'job.jd_uploaded': 'You uploaded a job description',
  'job.jd_downloaded': 'You downloaded a job description',
  'job.requirements_corrected': 'You corrected an opening’s requirements',

  'application.cv_uploaded': 'You uploaded CVs',
  'application.cv_downloaded': 'You downloaded a CV',
  'application.screening_retried': 'You re-ran a screening',
  'application.shortlisted': 'You moved a candidate to interview',
  'application.rejected': 'You rejected a candidate',
};

/**
 * The sentence for an action, or the action itself.
 *
 * A new action from a newer server has no sentence here, and showing the raw
 * action string is better than hiding the entry or saying "unknown activity":
 * the trail's whole job is to be complete, and a line somebody can search for
 * beats one that is not there.
 */
export function sentenceFor(action: string): string {
  return ACTION_SENTENCES[action] ?? action;
}

/** The filter tabs, and what each sends. "All" correctly becomes no filter. */
export const ACTIVITY_FILTERS = ['All', 'Account', 'Openings', 'Candidates'] as const;

export type ActivityFilter = (typeof ACTIVITY_FILTERS)[number];

export const CATEGORY_BY_FILTER = {
  All: undefined,
  Account: 'auth',
  Openings: 'job',
  Candidates: 'application',
} as const satisfies Record<ActivityFilter, AuditCategory | undefined>;

/** How far back to look. Days rather than a date picker: the question a person
 * asks of their own history is "recently", and two calendars to answer it is
 * more machinery than the question deserves. */
export const PERIODS = {
  '7': 'Last 7 days',
  '30': 'Last 30 days',
  '': 'All time',
} as const;

export type Period = keyof typeof PERIODS;

/** The `since` a period means, or nothing at all for "all time". Computed when
 * the question is asked rather than held, so a page left open overnight does
 * not keep yesterday's window. */
export function since(period: Period): string | undefined {
  if (!period) return undefined;
  const from = new Date();
  from.setDate(from.getDate() - Number(period));
  return from.toISOString();
}
