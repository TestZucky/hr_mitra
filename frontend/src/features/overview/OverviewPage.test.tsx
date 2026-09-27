import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import type { CandidateSummary } from '@/types';
import { OverviewPage } from './OverviewPage';

/**
 * The attention band, for what it promises: each count is the API's, each
 * card opens the candidates list narrowed the way it was counted, and a pile
 * of none is left out.
 */

const {
  fetchAttention,
  fetchCandidates,
  fetchInterviewAllowance,
  fetchJobs,
  fetchApplicationStats,
} = vi.hoisted(() => ({
  fetchAttention: vi.fn(),
  fetchInterviewAllowance: vi.fn(),
  fetchCandidates: vi.fn(),
  fetchJobs: vi.fn(),
  fetchApplicationStats: vi.fn(),
}));
vi.mock('@/features/candidates/api', () => ({
  fetchAttention,
  fetchCandidates,
  fetchInterviewAllowance,
}));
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
  fetchAttention.mockReset().mockResolvedValue({
    toReview: 3,
    interviewsToDecide: 1,
    expiredInterviews: 0,
    physicalInterview: 0,
    unreadable: 240,
  });
  fetchCandidates.mockReset().mockResolvedValue({ items: rows(1), nextCursor: null });
  fetchInterviewAllowance.mockReset().mockResolvedValue({ used: 2, allowance: 5 });
});

describe('OverviewPage', () => {
  it('counts what is waiting on the HR, and leaves out what is not', async () => {
    renderPage();

    const band = await screen.findByRole('region', { name: /3 things need your attention/ });
    expect(within(band).getByText('1 interview needs your decision')).toBeVisible();
    expect(within(band).getByText('3 candidates need your review')).toBeVisible();
    // Exact, however many there are.
    expect(within(band).getByText('240 CVs could not be read')).toBeVisible();
    expect(within(band).queryByText(/expired/)).not.toBeInTheDocument();
    expect(within(band).queryByText(/physical interview/)).not.toBeInTheDocument();
    // Each card opens the candidates list narrowed the way it was counted.
    expect(within(band).getByRole('link', { name: /decide/i })).toHaveAttribute(
      'href',
      '/candidates?interview=UNSURE',
    );
    expect(within(band).getByRole('link', { name: /review candidates/i })).toHaveAttribute(
      'href',
      '/candidates?status=SCREENED&decision=REVIEW',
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

  it('says when the free AI phone screens are used up, and where to get more', async () => {
    fetchInterviewAllowance.mockResolvedValue({ used: 5, allowance: 5 });
    renderPage();

    const notice = await screen.findByRole('status');
    expect(notice).toHaveTextContent('All 5 free AI phone screens are used');
    expect(notice).toHaveTextContent(/call them yourself/);
    expect(screen.getByRole('link', { name: /paid plan/i })).toHaveAttribute(
      'href',
      '/contact?topic=BILLING',
    );
  });

  it('warns at the last one, and says nothing while there are more', async () => {
    fetchInterviewAllowance.mockResolvedValue({ used: 4, allowance: 5 });
    renderPage();
    expect(await screen.findByRole('status')).toHaveTextContent(
      '1 of 5 free AI phone screens left',
    );
  });

  it('shows no notice while several are left', async () => {
    renderPage();
    await screen.findByText(/Candidate 0/);
    expect(screen.queryByText(/free AI phone screens/)).not.toBeInTheDocument();
  });
});
