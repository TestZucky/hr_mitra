import { useCallback, useEffect, useState } from 'react';
import type { Allowance, FreePlan } from '@/types';
import { fetchFreePlan } from './api';

/**
 * The free plan's limits, asked once per visit and again on `refresh`, after
 * something that spends one. **Null until it is known, and when it cannot be
 * read**: every warning it feeds is advice, and a failed read must not stand
 * between the HR and something the API would allow.
 */
export function useFreePlan(): { freePlan: FreePlan | null; refresh: () => void } {
  const [freePlan, setFreePlan] = useState<FreePlan | null>(null);
  const [asked, setAsked] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchFreePlan(controller.signal)
      .then(setFreePlan)
      .catch(() => undefined);
    return () => controller.abort();
  }, [asked]);

  const refresh = useCallback(() => setAsked((count) => count + 1), []);
  return { freePlan, refresh };
}

export function leftOf(allowance: Allowance): number {
  return Math.max(allowance.allowance - allowance.used, 0);
}

/** Whether all of this limit is used. False while it is not known. */
export function usedUp(allowance: Allowance | null | undefined): boolean {
  return allowance != null && leftOf(allowance) === 0;
}

/**
 * Close enough to the limit to say so before it refuses something: the last
 * fifth of it, and never less than the last one: the last 2 of 10 openings,
 * 10 of 50 AI phone screens, 100 of 500 CVs.
 */
export function runningLow(allowance: Allowance | null | undefined): boolean {
  return allowance != null && leftOf(allowance) <= Math.max(1, Math.floor(allowance.allowance / 5));
}
