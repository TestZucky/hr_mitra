import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import type { CandidateSummary } from '@/types';
import { OverviewPage } from './OverviewPage';

/**
 * The attention band, for what it promises: each count is the candidates
 * under that stage's filter, a full page is said as "100+" rather than as an
 * exact figure it is not, and a pile of none is left out.
 */

const { fetchCandidates, fetchJobs, fetchApplicationStats } = vi.hoisted(() => ({
  fetchCandidates: vi.fn(),
  fetchJobs: vi.fn(),
  fetchApplicationStats: vi.fn(),
}));
vi.mock('@/features/candidates/api', () => ({ fetchCandidates }));
vi.mock('@/features/jobs/api', () => ({ fetchJobs, fetchApplicationStats }));

function rows(count: number): CandidateSummary[] {
  return Array.from({ length: count }, (_, index) => ({
    id: `app-${index}`,
    cvFileName: `cv-${index}.pdf`,
    status: 'SCREENED',
    failureReason: null,
    candidateName: `Candidate ${index}`,
    candidateEmail: null,
    candidatePhoneNumber: null,
    decision: 'REVIEW',
    reason: null,
    matchPercent: 55,
    job: { id: 'job-1', title: 'Data Engineer' },
  }));
}

function renderPage() {
  const auth = { user: { name: 'Asha Menon' } } as AuthContextValue;
  render(
    <MemoryRouter>
      <AuthContext value={auth}>
        <OverviewPage />
      </AuthContext>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  fetchJobs.mockReset().mockResolvedValue({ items: [], nextCursor: null });
  fetchApplicationStats.mockReset();
  fetchCandidates.mockReset().mockImplementation((query: { status?: string; limit: number }) => {
    if (query.status === 'SCREENED') return Promise.resolve({ items: rows(3), nextCursor: null });
    if (query.status === 'TELEPHONIC_ROUND') {
      return Promise.resolve({ items: rows(100), nextCursor: 'more' });
    }
    if (query.status === 'SHORTLISTED') return Promise.resolve({ items: [], nextCursor: null });
    return Promise.resolve({ items: rows(1), nextCursor: null });
  });
});

describe('OverviewPage', () => {
  it('counts what is waiting on the HR, and leaves out what is not', async () => {
    renderPage();

    const band = await screen.findByRole('region', { name: /2 things need your attention/ });
    expect(within(band).getByText('3 candidates need your review')).toBeVisible();
    // A full page is a floor, not a count.
    expect(within(band).getByText('100+ in the telephonic round')).toBeVisible();
    expect(within(band).queryByText(/physical interview/)).not.toBeInTheDocument();
    // Each card opens the candidates list narrowed the way it was counted.
    expect(within(band).getByRole('link', { name: /review candidates/i })).toHaveAttribute(
      'href',
      '/candidates?status=SCREENED&decision=REVIEW',
    );
    expect(fetchCandidates).toHaveBeenCalledWith(
      { status: 'SCREENED', decision: 'REVIEW', limit: 100 },
      expect.anything(),
    );
  });

  it('says what last happened to each recent candidate, and where', async () => {
    renderPage();

    const feed = (await screen.findByRole('heading', { name: 'Recent activity' })).closest(
      'section',
    ) as HTMLElement;
    const row = within(feed).getByRole('button', { name: /candidate 0/i });
    expect(row).toHaveTextContent('CV screened · Needs your review');
    expect(row).toHaveTextContent('Data Engineer');
  });
});
