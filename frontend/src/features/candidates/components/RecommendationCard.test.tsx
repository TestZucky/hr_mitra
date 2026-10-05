import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import type { ApplicationStatus, Screening } from '@/types';
import { RecommendationCard } from './RecommendationCard';

/**
 * The AI's view of the CV stays as it was, but once the candidate has moved
 * on it must not read as something still waiting on the HR.
 */

const REVIEW = {
  decision: 'REVIEW',
  matchPercent: 62,
  matchedRequirements: [],
  missingRequirements: [],
  uncertainRequirements: [],
} as unknown as Screening;

function renderCard(status: ApplicationStatus, screening: Screening = REVIEW) {
  render(
    <MemoryRouter>
      <RecommendationCard
        applicationId="app-1"
        status={status}
        screening={screening}
        onSeeAll={vi.fn()}
      />
    </MemoryRouter>,
  );
}

describe('RecommendationCard', () => {
  it('asks for a review while the candidate waits on one', () => {
    renderCard('SCREENED');
    expect(screen.getByText('Needs your review')).toBeVisible();
    expect(screen.queryByText(/^Since/)).not.toBeInTheDocument();
  });

  it('says where the candidate went once they have moved on', () => {
    renderCard('SHORTLISTED');
    expect(screen.queryByText('Needs your review')).not.toBeInTheDocument();
    expect(screen.getByText('Unsure')).toBeVisible();
    expect(screen.getByText('Since shortlisted.')).toBeVisible();
  });

  it('keeps a PASS the HR overruled, with what happened since', () => {
    renderCard('REJECTED', { ...REVIEW, decision: 'PASS' });
    expect(screen.getByText('Pass')).toBeVisible();
    expect(screen.getByText('Since rejected.')).toBeVisible();
  });
});
