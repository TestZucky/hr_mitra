import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Interview } from '@/types';
import { InterviewDigestCard } from './InterviewDigestCard';

/**
 * The telephonic round on the overview (2026-10-02): the call's score out of
 * 100, the one its result was decided on, and each answer's points of its
 * question's weight, never marks out of 10.
 */

const SCORED = {
  id: 'int-1',
  status: 'COMPLETED',
  result: 'UNSURE',
  score: 74,
  summary: null,
  answers: [
    {
      question: 'What do you do?',
      answer: 'I build payout APIs.',
      startMs: 0,
      endMs: 1000,
      answered: true,
      score: 8,
      reason: 'Specific.',
      quote: 'payout APIs',
      weight: 15,
      points: 12,
    },
  ],
} as unknown as Interview;

describe('InterviewDigestCard', () => {
  it('shows the score out of 100 and each answer’s points', () => {
    render(
      <InterviewDigestCard
        state={{
          interview: SCORED,
          status: 'ready',
          error: null,
          refresh: vi.fn(),
          apply: vi.fn(),
        }}
        onOpen={vi.fn()}
      />,
    );

    expect(screen.getByText('Score: 74/100')).toBeVisible();
    expect(screen.getByText('12/15')).toBeVisible();
    expect(screen.queryByText('8/10')).not.toBeInTheDocument();
  });
});
