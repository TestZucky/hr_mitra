import { describe, expect, it } from 'vitest';
import type { InterviewAnswer } from '@/types';
import { answerMark } from './interviewResult';

function answer(overrides: Partial<InterviewAnswer>): InterviewAnswer {
  return {
    question: 'How did you keep the backend easy to extend?',
    answer: 'I follow SOLID principles.',
    answered: true,
    score: 3,
    reason: 'General ideas, no example.',
    quote: null,
    ...overrides,
  } as InterviewAnswer;
}

describe('answerMark', () => {
  it('shows half a point rather than rounding it away (2026-10-05)', () => {
    // 3/10 of 15 is 4.5; shown as 4, the rows added up to less than the score.
    expect(answerMark(answer({ weight: 15, points: 4.5 }))).toBe('4.5/15');
    expect(answerMark(answer({ weight: 15, points: 12 }))).toBe('12/15');
  });
});
