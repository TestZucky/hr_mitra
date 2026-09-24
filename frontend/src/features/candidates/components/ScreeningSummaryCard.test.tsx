import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { Screening } from '@/types';
import { ScreeningSummaryCard } from './ScreeningSummaryCard';

/**
 * The screening result, in the shape the TDD asks for.
 *
 * Two of these tests are about what the card **does not** show. The headline
 * score is gone because the TDD says so in as many words — "AI Score: 87%" is
 * a summary of a judgement nobody can check — and "key strengths" and "points
 * of concern" went with it, because a bulleted strength is the model's opinion
 * with nothing behind it.
 *
 * The rest is about the distinction that keeps this product honest: missing and
 * uncertain are not the same answer. Missing is "the CV does not have this";
 * uncertain is "the CV does not say enough to tell". A screen that collapsed
 * them would let a thin CV read as a failing one.
 */

function screening(overrides: Partial<Screening> = {}): Screening {
  return {
    matchPercent: null,
    decision: 'PASS',
    matchedRequirements: [{ label: 'Python', evidence: 'Python, Go, PostgreSQL' }],
    missingRequirements: [],
    uncertainRequirements: [],
    reason: 'Candidate meets the minimum experience and required backend skills.',
    ...overrides,
  };
}

function section(title: string): HTMLElement {
  return screen.getByRole('heading', { name: new RegExp(title) }).closest('section') as HTMLElement;
}

describe('ScreeningSummaryCard', () => {
  it('leads with the decision and the sentence behind it', () => {
    render(<ScreeningSummaryCard screening={screening({ decision: 'REVIEW' })} />);

    expect(screen.getByText('REVIEW')).toBeVisible();
    expect(
      screen.getByText('Candidate meets the minimum experience and required backend skills.'),
    ).toBeVisible();
  });

  it('shows the words a matched requirement was matched on', () => {
    // Without evidence an item is uncertain, never matched (T17.2) — so a tick
    // with nothing behind it is the one thing this card must not show.
    render(<ScreeningSummaryCard screening={screening()} />);

    const matched = section('Met');
    expect(within(matched).getByText('Python')).toBeVisible();
    expect(within(matched).getByText('Python, Go, PostgreSQL')).toBeVisible();
  });

  it('keeps missing and uncertain apart', () => {
    render(
      <ScreeningSummaryCard
        screening={screening({
          decision: 'REVIEW',
          missingRequirements: [{ label: 'AWS', evidence: null }],
          uncertainRequirements: [
            { label: '4 years experience', evidence: 'no dates given for earlier roles' },
          ],
        })}
      />,
    );

    // They share the "Not met" column, because the HR's question is "what is
    // not settled" — but not the mark beside them. "The CV does not have AWS"
    // and "the CV does not say how long they have worked" are different
    // answers, and only one of them is a shortfall.
    const notMet = section('Not met');
    expect(within(notMet).getByText('AWS')).toBeVisible();
    expect(within(notMet).getByText('Not in the CV.')).toBeVisible();
    expect(within(notMet).getByText('4 years experience')).toBeVisible();
    // The unsettled one keeps the CV's own words, which is what says it was
    // mentioned and simply not settled.
    expect(within(notMet).getByText('no dates given for earlier roles')).toBeVisible();
  });

  it('says an empty column is empty rather than leaving a hole in the pair', () => {
    // A PASS with nothing missing is the ordinary case. Both columns stay —
    // dropping one would leave a single list that could be read as either.
    render(<ScreeningSummaryCard screening={screening()} />);

    expect(screen.getByRole('heading', { name: /Met/ })).toBeVisible();
    expect(
      within(section('Not met')).getByText('Everything this opening asks for was found.'),
    ).toBeVisible();
  });

  it('shows a rejection as its reason, even with nothing matched', () => {
    // The TDD's rejection example is one sentence about one requirement. A card
    // that needed a matched list to say anything would show an empty box here.
    render(
      <ScreeningSummaryCard
        screening={screening({
          decision: 'REJECT',
          matchedRequirements: [],
          missingRequirements: [],
          reason: 'Candidate has 2.1 years of experience. The job requires a minimum of 4 years.',
        })}
      />,
    );

    expect(screen.getByText('REJECT')).toBeVisible();
    expect(
      screen.getByText(
        'Candidate has 2.1 years of experience. The job requires a minimum of 4 years.',
      ),
    ).toBeVisible();
  });

  it('shows no score, and no strengths or concerns', () => {
    render(
      <ScreeningSummaryCard
        screening={screening({ missingRequirements: [{ label: 'AWS', evidence: null }] })}
      />,
    );

    const card = screen.getByText(/CV screening/).closest('div') as HTMLElement;
    expect(card.textContent).not.toMatch(/\d+%/);
    expect(screen.queryByText(/Key strengths/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Points of concern/i)).not.toBeInTheDocument();
  });

  it('says a CV has not been screened rather than showing an empty result', () => {
    render(<ScreeningSummaryCard screening={null} />);

    expect(screen.getByText('Screening in progress')).toBeVisible();
    expect(screen.queryByRole('heading', { name: /Met/ })).not.toBeInTheDocument();
  });
});
