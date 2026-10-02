/**
 * Pay As You Scan's prices and the estimate built on them, in one place
 * (`docs/plans-and-credits.md`). The landing page's pricing card and time
 * calculator read them here, and so must the billing page's estimator and
 * anything on the overview that suggests what to buy, so no two screens can
 * quote a different price or pass rate.
 *
 * A copy of the server's numbers while nothing is billed: when billing is
 * built (T33.3, T33.5) the server's settings decide the amount, and these must
 * match them.
 */

/** A CV screened: costs us about ₹0.35. */
/** The free plan, as the landing page shows it: the server's allowances
 * (`backend/app/core/config.py`). Raised for the experimenting phase
 * (2026-10-02), back to 50 / 5 / 5 once established. */
export const FREE_PLAN = { cvs: 500, openings: 10, calls: 50 } as const;

export const CV_PRICE_RUPEES = 10;

/** An AI phone screen: its estimated cost (₹24 for up to 10 minutes) + ₹5. */
export const CALL_PRICE_RUPEES = 29;

/** The share of CVs expected to pass to an AI phone screen, when the HR has
 * no history of their own: one in ten. */
export const DEFAULT_PASS_SHARE = 0.1;

export interface Estimate {
  cvs: number;
  calls: number;
  priceRupees: number;
}

/** What to buy for `cvs` CVs at `passShare`: every expected pass gets a call,
 * so the calls round up. */
export function estimate(cvs: number, passShare: number = DEFAULT_PASS_SHARE): Estimate {
  const calls = Math.ceil(cvs * passShare);
  return { cvs, calls, priceRupees: cvs * CV_PRICE_RUPEES + calls * CALL_PRICE_RUPEES };
}
