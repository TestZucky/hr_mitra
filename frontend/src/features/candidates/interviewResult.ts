import type { Interview, InterviewAnswer, InterviewResult } from '@/types';

/** How an interview's result is said, and in what colour, shared by the
 * telephonic round's card and its digest on the overview. */
export const RESULT: Record<InterviewResult, { label: string; tone: string }> = {
  PASS: {
    label: 'Passed, shortlisted',
    tone: 'border-pass-line bg-pass-tint text-pass',
  },
  UNSURE: { label: 'Needs your decision', tone: 'border-review-line bg-review-tint text-review' },
  FAIL: { label: 'Did not pass, rejected', tone: 'border-reject-line bg-reject-tint text-reject' },
};

/** The call's score out of 100 (2026-10-02): the saved one the result was
 * decided on, or for a call scored before it was saved, its points added up.
 * Null for a call scored on the older marks out of 10. */
export function callScore(interview: Interview): number | null {
  if (interview.score !== null && interview.score !== undefined) return interview.score;
  const answers = interview.answers ?? [];
  if (!answers.some((answer) => answer.weight != null)) return null;
  return answers.reduce((sum, answer) => sum + (answer.points ?? 0), 0);
}

/** One answer's mark: its points of the question's weight, "Noted" for a
 * question worth nothing, out of 10 on a call scored before weights. */
export function answerMark(answer: InterviewAnswer): string {
  if (answer.weight != null) {
    if (answer.weight === 0) return answer.answered ? 'Noted' : 'Not answered';
    return `${answer.points ?? 0}/${answer.weight}`;
  }
  return answer.answered ? `${answer.score}/10` : 'Not answered';
}
