import { render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { ScoreBreakdown } from '@/types';
import { ScoreBreakdownList } from './ScoreBreakdownList';

const empty = { weight: 0, points: 0, items: [] };

describe('ScoreBreakdownList', () => {
  it('shows each part the opening asks about, and the flags beside the score', () => {
    const breakdown: ScoreBreakdown = {
      rubric: 'cv-v1',
      total: 76,
      parts: {
        must_have_skills: { weight: 50, points: 38, items: [] },
        relevant_experience: { weight: 36, points: 36, items: [] },
        nice_to_have_skills: { weight: 14, points: 2, items: [] },
        role_match: empty,
        domain: empty,
        education_certifications: empty,
        achievements_projects: empty,
      },
      flags: ['Location: the CV does not show Pune.'],
    };

    render(<ScoreBreakdownList breakdown={breakdown} />);

    expect(screen.getByText('Score: 76/100')).toBeVisible();
    expect(screen.getByText('38/50')).toBeVisible();
    // A part the opening never asked about is not shown as 0/0.
    expect(screen.queryByText('Domain')).not.toBeInTheDocument();
    expect(screen.getByText('Location: the CV does not show Pune.')).toBeVisible();
  });

  it('grows each bar from empty to the share of its part the CV earned', async () => {
    const breakdown: ScoreBreakdown = {
      rubric: 'cv-v1',
      total: 50,
      parts: {
        must_have_skills: { weight: 40, points: 30, items: [] },
        relevant_experience: empty,
        nice_to_have_skills: empty,
        role_match: empty,
        domain: empty,
        education_certifications: empty,
        achievements_projects: empty,
      },
      flags: [],
    };

    const { container } = render(<ScoreBreakdownList breakdown={breakdown} />);
    const bar = container.querySelector<HTMLElement>('[aria-hidden] > div');

    expect(bar?.style.width).toBe('0%');
    await waitFor(() => expect(bar?.style.width).toBe('75%'));
  });
});
