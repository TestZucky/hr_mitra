import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { Screening } from '@/types';
import { WhatToCheckCard } from './WhatToCheckCard';

/**
 * What is still open about a candidate, as things to put to them.
 *
 * The one thing worth protecting is that **it invents nothing**. Every line is
 * a requirement the screening already reported; the moment this card can show
 * a point that is not in the screening it has started writing an interview for
 * a job it has never read, and the HR is right to stop trusting the rest of
 * the page.
 */

function screening(overrides: Partial<Screening> = {}): Screening {
  return {
    matchPercent: null,
    decision: 'REVIEW',
    reason: 'Meets the backend requirements; the CV does not settle the location.',
    matchedRequirements: [{ label: 'Python', evidence: 'Python, Go, PostgreSQL' }],
    missingRequirements: [],
    uncertainRequirements: [],
    ...overrides,
  };
}

describe('WhatToCheckCard', () => {
  it('asks about what the CV left unsettled before what it left out', () => {
    render(
      <WhatToCheckCard
        screening={screening({
          uncertainRequirements: [{ label: 'Based in Pune', evidence: null }],
          missingRequirements: [{ label: 'Kubernetes', evidence: null }],
        })}
      />,
    );

    // A conversation resolves "the CV does not say" — the candidate may well
    // have it and simply not have written it down.
    const points = screen
      .getAllByRole('listitem')
      .filter((item) => item.querySelector('ul'))
      .map((item) => item.textContent ?? '');
    expect(points[0]).toContain('Based in Pune');
    expect(points[0]).toContain('does not say enough to settle it');
    expect(points[1]).toContain('Kubernetes');
    expect(points[1]).toContain('Nothing in the CV covers it');
  });

  it('asks a question that fits the kind of thing that is open', () => {
    render(
      <WhatToCheckCard
        screening={screening({ missingRequirements: [{ label: 'Pune, hybrid', evidence: null }] })}
        requirements={[
          {
            kind: 'LOCATION',
            label: 'Pune, hybrid',
            necessity: 'REQUIRED',
            alternatives: [],
            minimumYears: null,
          },
        ]}
      />,
    );

    // "Do you hold it, or an equivalent?" is the right question about a
    // certification and nonsense about a location.
    expect(
      screen.getByText('This opening is Pune, hybrid. Is that something you can do?'),
    ).toBeVisible();
  });

  it("still asks something when the opening's list has not arrived", () => {
    render(
      <WhatToCheckCard
        screening={screening({ missingRequirements: [{ label: 'Kubernetes', evidence: null }] })}
      />,
    );

    // The kinds come from a second request. Falling back to a question that is
    // true of anything beats the card going quiet while it is in flight.
    expect(
      screen.getByText('Nothing in the CV covers Kubernetes. What is your experience with it?'),
    ).toBeVisible();
  });

  it('leaves out what the CV already proved', () => {
    render(
      <WhatToCheckCard
        screening={screening({
          uncertainRequirements: [{ label: 'Based in Pune', evidence: null }],
        })}
      />,
    );

    // Matched requirements have evidence and are listed with it on the
    // screening card. A checklist that repeated them would be a list of things
    // not to bother asking about.
    expect(screen.queryByText('Python')).not.toBeInTheDocument();
  });

  it('says so when nothing is outstanding, rather than showing an empty list', () => {
    render(<WhatToCheckCard screening={screening({ decision: 'PASS' })} />);

    expect(screen.getByText(/nothing here is outstanding/i)).toBeVisible();
    expect(screen.queryAllByRole('listitem')).toHaveLength(0);
  });

  it('shows nothing at all before anything has been screened', () => {
    // An empty checklist over a CV nobody has read would be a claim.
    const { container } = render(<WhatToCheckCard screening={null} />);

    expect(container).toBeEmptyDOMElement();
  });
});
