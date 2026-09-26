import type { InterviewResult } from '@/types';

/** How an interview's result is said, and in what colour — shared by the
 * telephonic round's card and its digest on the overview. */
export const RESULT: Record<InterviewResult, { label: string; tone: string }> = {
  PASS: {
    label: 'Passed — moved to physical interview',
    tone: 'border-pass-line bg-pass-tint text-pass',
  },
  UNSURE: { label: 'Needs your decision', tone: 'border-review-line bg-review-tint text-review' },
  FAIL: { label: 'Did not pass — rejected', tone: 'border-reject-line bg-reject-tint text-reject' },
};
