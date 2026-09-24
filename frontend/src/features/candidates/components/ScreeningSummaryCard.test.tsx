import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Screening } from '@/types';
import { ScreeningSummaryCard } from './ScreeningSummaryCard';

/**
 * The requirements, met and not met, with the CV's words one click away.
 *
 * Since T39.5 the card is the two columns and nothing else: the verdict is the
 * badge beside the candidate's name, and the columns are the reason, item by
 * item. What still matters most is the distinction that keeps this product
 * honest — missing is "the CV does not have this", uncertain is "the CV does
 * not say enough to tell" — and that every match can be checked against the
 * words it was matched on.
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
  it('has no header of its own, and no reason sentence', () => {
    // The verdict moved beside the name; the columns below say why.
    render(<ScreeningSummaryCard screening={screening({ decision: 'REVIEW' })} />);

    expect(screen.queryByText('CV screening')).not.toBeInTheDocument();
    expect(screen.queryByText('REVIEW')).not.toBeInTheDocument();
    expect(
      screen.queryByText('Candidate meets the minimum experience and required backend skills.'),
    ).not.toBeInTheDocument();
  });

  it('keeps the words a match was made on behind an arrow, one click away', async () => {
    // Without evidence an item is uncertain, never matched (T17.2) — so the
    // quote must still be there to check. It is just not always open.
    render(<ScreeningSummaryCard screening={screening()} />);

    const toggle = within(section('Met')).getByRole('button', { name: /Python/ });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Python, Go, PostgreSQL')).not.toBeInTheDocument();

    await userEvent.click(toggle);

    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('Python, Go, PostgreSQL')).toBeVisible();
  });

  it('keeps missing and uncertain apart, in words as well as marks', () => {
    render(
      <ScreeningSummaryCard
        screening={screening({
          decision: 'REVIEW',
          missingRequirements: [{ label: 'AWS', evidence: null }],
          uncertainRequirements: [{ label: '4 years experience', evidence: null }],
        })}
      />,
    );

    // Same column, because the HR's question is "what is not settled" — but
    // "does not have" and "does not say" are different answers, and a screen
    // reader, which never sees the marks, hears which is which.
    const notMet = section('Not met');
    expect(within(notMet).getByText(/Not in the CV:/)).toBeInTheDocument();
    expect(within(notMet).getByText('AWS')).toBeVisible();
    expect(within(notMet).getByText(/The CV does not say:/)).toBeInTheDocument();
    expect(within(notMet).getByText('4 years experience')).toBeVisible();
    // An item with nothing to quote has no arrow promising more.
    expect(within(notMet).queryByRole('button')).not.toBeInTheDocument();
  });

  it('says an empty column is empty rather than leaving a hole in the pair', () => {
    render(<ScreeningSummaryCard screening={screening()} />);

    expect(screen.getByRole('heading', { name: /Met/ })).toBeVisible();
    expect(
      within(section('Not met')).getByText('Everything this opening asks for was found.'),
    ).toBeVisible();
  });

  it('says a CV has not been screened rather than showing an empty result', () => {
    render(<ScreeningSummaryCard screening={null} />);

    expect(screen.getByText('Screening in progress')).toBeVisible();
    expect(screen.queryByRole('heading', { name: /Met/ })).not.toBeInTheDocument();
  });
});
