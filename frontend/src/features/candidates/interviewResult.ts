import type { ApplicationStatus, Interview, InterviewAnswer, InterviewResult } from '@/types';

const TONE = {
  pass: 'border-pass-line bg-pass-tint text-pass',
  review: 'border-review-line bg-review-tint text-review',
  reject: 'border-reject-line bg-reject-tint text-reject',
};

/** What the call concluded, said as the AI's: the candidate may have been
 * moved since. */
const CALL: Record<InterviewResult, string> = {
  PASS: 'Passed',
  UNSURE: 'AI unsure',
  FAIL: 'Did not pass',
};

/**
 * How an interview's result is said, and in what colour, given where the
 * candidate is now. Shared by the telephonic round's card and its digest.
 *
 * **The AI's call, then the HR's decision.** A PASS shortlists and a FAIL
 * rejects on their own, so those read as one; an UNSURE call, or one the HR
 * overruled, says both, in the colour of the decision. "Needs your decision"
 * only while nobody has made one.
 */
export function verdictOf(
  result: InterviewResult,
  status: ApplicationStatus,
): { label: string; tone: string } {
  if (status === 'SHORTLISTED') {
    return {
      label: result === 'PASS' ? 'Passed, shortlisted' : `${CALL[result]}, you shortlisted`,
      tone: TONE.pass,
    };
  }
  if (status === 'REJECTED') {
    return {
      label: result === 'FAIL' ? 'Did not pass, rejected' : `${CALL[result]}, you rejected`,
      tone: TONE.reject,
    };
  }
  if (result === 'UNSURE') return { label: 'Needs your decision', tone: TONE.review };
  return { label: CALL[result], tone: result === 'PASS' ? TONE.pass : TONE.reject };
}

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
