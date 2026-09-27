import { useEffect, useState } from 'react';
import type { InterviewAllowance } from '@/types';
import { fetchInterviewAllowance } from './api';

/**
 * The free plan's AI phone screens, asked once per visit. **Null until it is
 * known, and when it cannot be read**: the warning it feeds is advice, and a
 * failed read must not stand between the HR and a move the API would allow.
 */
export function useInterviewAllowance(): InterviewAllowance | null {
  const [allowance, setAllowance] = useState<InterviewAllowance | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchInterviewAllowance(controller.signal)
      .then(setAllowance)
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  return allowance;
}

/** Whether every free AI phone screen has been sent. */
export function aiPhoneScreensUsedUp(allowance: InterviewAllowance | null): boolean {
  return allowance !== null && allowance.used >= allowance.allowance;
}
