import { DEFAULT_PASS_SHARE } from '@/features/plan/payAsYouScan';

/*
 * The time one role's screening takes, by hand and with HR Mitra: the one
 * model behind the Time Calculator and the working day in [[Difference]], so
 * the two can never quote different numbers.
 *
 * The assumptions behind every number, in one place so they can be argued
 * with, and deliberately pessimistic about us wherever there was a choice,
 * because a calculator that flatters the product is worth nothing to the
 * person reading it.
 *
 * Read at 6 minutes a CV, the middle of the 5 to 7 a careful screen takes. One
 * in ten is worth a call, 10 calls out of 100 CVs: the same share Pay As You
 * Scan's estimator assumes (`DEFAULT_PASS_SHARE`), so the two never disagree.
 * A manual phone screen is costed at 10 minutes, dialling, talking and writing
 * it down, with the no-shows and the call-backs left out.
 *
 * Our side: 5 minutes to set the role up and upload, matching the "under 5
 * minutes" promise in How It Works. One CV in ten lands in the grey band just
 * under the bar (D23), a verdict only the HR can settle, at 2 minutes each
 * with the evidence already laid out. The calls are the AI voice interview
 * (D21): sent, held, scored and moved without anyone watching, so the HR's
 * part is a minute reading each digest. Then 2 minutes a candidate to decide.
 *
 * At 100 CVs this lands on 12h 10m against 55m.
 */
const MINUTES_PER_RESUME = 6;
const SHORTLIST_SHARE = DEFAULT_PASS_SHARE;
const MINUTES_PER_CALL = 10;
const MANUAL_DECISION_MINUTES = 3;
const SETUP_MINUTES = 5;
const GREY_BAND_SHARE = 0.1;
const GREY_BAND_MINUTES = 2;
const DIGEST_MINUTES = 1;
const REVIEW_MINUTES = 2;

export interface Stage {
  name: string;
  /** Minutes of the HR's own time, by hand. */
  manual: number;
  /** Minutes of the HR's own time, with HR Mitra. */
  mitra: number;
}

/** The funnel for one role, stage by stage: reading, calling, deciding. */
export function funnel(resumes: number): Stage[] {
  const shortlisted = Math.max(1, Math.round(resumes * SHORTLIST_SHARE));
  return [
    {
      name: 'Read every CV against the opening',
      manual: resumes * MINUTES_PER_RESUME,
      mitra: SETUP_MINUTES + Math.round(resumes * GREY_BAND_SHARE) * GREY_BAND_MINUTES,
    },
    {
      name: 'Phone screen the shortlist',
      manual: shortlisted * MINUTES_PER_CALL,
      mitra: shortlisted * DIGEST_MINUTES,
    },
    {
      name: 'Compare and decide',
      manual: shortlisted * MANUAL_DECISION_MINUTES,
      mitra: shortlisted * REVIEW_MINUTES,
    },
  ];
}

export function totalMinutes(stages: Stage[], side: 'manual' | 'mitra'): number {
  return stages.reduce((total, stage) => total + stage[side], 0);
}

/** How many CVs a stretch of reading gets through, by hand. */
export function resumesRead(minutes: number): number {
  return Math.floor(minutes / MINUTES_PER_RESUME);
}
