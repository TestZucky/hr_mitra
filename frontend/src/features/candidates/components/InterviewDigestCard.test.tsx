import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Interview } from '@/types';
import { InterviewDigestCard } from './InterviewDigestCard';

/**
 * The telephonic round on the overview (2026-10-03): a short summary, the
 * verdict, the score out of 100, the app's notes and the model's account,
 * then the way to the detailed report. Each question is on the report.
 */

const SCORED = {
  id: 'int-1',
  status: 'COMPLETED',
  result: 'UNSURE',
  score: 74,
  summary:
    'Score 74/100; this opening’s 60% bar passes at 70 and rejects under 40. Clear on payouts.',
  notes: [
    'Notice period 30 days.',
    'Score 74/100; this opening’s 60% bar passes at 70 and rejects under 40.',
  ],
  narrative: 'Clear on payouts.',
  highlights: ['Already in Pune'],
  followUps: [],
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
  it('shows a short summary and leads to the detailed report', () => {
    const onOpen = vi.fn();
    render(
      <InterviewDigestCard
        state={{
          interview: SCORED,
          status: 'ready',
          error: null,
          refresh: vi.fn(),
          apply: vi.fn(),
        }}
        status="TELEPHONIC_ROUND"
        onOpen={onOpen}
      />,
    );

    expect(screen.getByLabelText('Score 74 out of 100')).toBeVisible();
    expect(screen.getByText('Needs your decision')).toBeVisible();
    // The bar note under the score, without repeating the score.
    expect(
      screen.getByText('This opening’s 60% bar passes at 70 and rejects under 40.'),
    ).toBeVisible();
    expect(screen.getByText('Notice period 30 days.')).toBeVisible();
    expect(screen.getByText('Clear on payouts.')).toBeVisible();
    // Good signs as in the result email; a list with nothing in it is left out.
    expect(screen.getByText('Already in Pune')).toBeVisible();
    expect(screen.queryByText('Check before the next round')).not.toBeInTheDocument();
    // Each question is on the report, not here.
    expect(screen.queryByText('12/15')).not.toBeInTheDocument();
    screen.getByRole('button', { name: 'See detailed report →' }).click();
    expect(onOpen).toHaveBeenCalled();
  });

  it('says the HR has decided once the candidate has moved on, not that it waits on them', () => {
    const state = {
      interview: SCORED,
      status: 'ready' as const,
      error: null,
      refresh: vi.fn(),
      apply: vi.fn(),
    };
    const { rerender } = render(
      <InterviewDigestCard state={state} status="SHORTLISTED" onOpen={vi.fn()} />,
    );
    expect(screen.getByText('AI unsure, you shortlisted')).toBeVisible();
    expect(screen.queryByText('Needs your decision')).not.toBeInTheDocument();

    rerender(<InterviewDigestCard state={state} status="REJECTED" onOpen={vi.fn()} />);
    expect(screen.getByText('AI unsure, you rejected')).toBeVisible();

    // An overruled call says both.
    rerender(
      <InterviewDigestCard
        state={{ ...state, interview: { ...SCORED, result: 'FAIL' } }}
        status="SHORTLISTED"
        onOpen={vi.fn()}
      />,
    );
    expect(screen.getByText('Did not pass, you shortlisted')).toBeVisible();
  });
});
