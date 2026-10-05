import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import type { CandidateSummary, FreePlan } from '@/types';
import { OverviewPage } from './OverviewPage';

/**
 * The attention band, for what it promises: each count is the API's, each
 * card opens the candidates list narrowed the way it was counted, and a pile
 * of none is left out.
 */

const {
  fetchAttention,
  fetchCandidates,
  fetchFreePlan,
  fetchJobs,
  fetchApplicationStats,
  markAttentionDone,
} = vi.hoisted(() => ({
  markAttentionDone: vi.fn(),
  fetchAttention: vi.fn(),
  fetchFreePlan: vi.fn(),
  fetchCandidates: vi.fn(),
  fetchJobs: vi.fn(),
  fetchApplicationStats: vi.fn(),
}));
vi.mock('@/features/candidates/api', () => ({
  fetchAttention,
  fetchCandidates,
  markAttentionDone,
}));
vi.mock('@/features/jobs/api', () => ({ fetchJobs, fetchApplicationStats }));
vi.mock('@/features/plan/api', () => ({ fetchFreePlan }));

/** A plan with room in every limit, but for the ones given. */
function plan(overrides: Partial<FreePlan> = {}): FreePlan {
  return {
    cvs: { used: 12, allowance: 50 },
    jobs: { used: 2, allowance: 5 },
    aiPhoneScreens: { used: 2, allowance: 5 },
    ...overrides,
  };
}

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
    noAiCall: 0,
    shortlisted: 0,
    unreadable: 240,
  });
  fetchCandidates.mockReset().mockResolvedValue({ items: rows(1), nextCursor: null });
  fetchFreePlan.mockReset().mockResolvedValue(plan());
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
    expect(within(band).queryByText(/shortlisted/)).not.toBeInTheDocument();
    // Each card opens the candidates list narrowed the way it was counted.
    expect(within(band).getByRole('link', { name: /decide/i })).toHaveAttribute(
      'href',
      '/candidates?interview=UNSURE&active=true&undone=INTERVIEW_TO_DECIDE',
    );
    expect(within(band).getByRole('link', { name: /review candidates/i })).toHaveAttribute(
      'href',
      '/candidates?status=SCREENED&decision=REVIEW&active=true&undone=TO_REVIEW',
    );
  });

  it('names the candidates who got no AI call, and lists just them', async () => {
    fetchAttention.mockResolvedValue({
      toReview: 0,
      interviewsToDecide: 0,
      expiredInterviews: 0,
      noAiCall: 3,
      shortlisted: 0,
      unreadable: 0,
    });
    renderPage();

    const band = await screen.findByRole('region', { name: /1 thing needs your attention/ });
    expect(within(band).getByText('3 candidates got no AI call')).toBeVisible();
    expect(within(band).getByRole('link', { name: /see candidates/i })).toHaveAttribute(
      'href',
      '/candidates?interview=NO_LINK&active=true&undone=NO_AI_CALL',
    );
  });

  it('marks a pile done and leaves it out', async () => {
    fetchAttention.mockResolvedValue({
      toReview: 0,
      interviewsToDecide: 0,
      expiredInterviews: 0,
      noAiCall: 0,
      shortlisted: 2,
      unreadable: 0,
    });
    markAttentionDone.mockResolvedValue(undefined);
    renderPage();

    const band = await screen.findByRole('region', { name: /1 thing needs your attention/ });
    await userEvent.click(within(band).getByRole('button', { name: /mark as done/i }));

    expect(markAttentionDone).toHaveBeenCalledWith('SHORTLISTED');
    expect(await screen.findByText(/nothing needs you right now/i)).toBeVisible();
  });

  it('keeps the pile and says so when marking it done fails', async () => {
    fetchAttention.mockResolvedValue({
      toReview: 0,
      interviewsToDecide: 0,
      expiredInterviews: 0,
      noAiCall: 0,
      shortlisted: 2,
      unreadable: 0,
    });
    markAttentionDone.mockRejectedValue(new Error('offline'));
    renderPage();

    const band = await screen.findByRole('region', { name: /1 thing needs your attention/ });
    await userEvent.click(within(band).getByRole('button', { name: /mark as done/i }));

    expect(await within(band).findByRole('alert')).toHaveTextContent(
      /could not mark this as done/i,
    );
    expect(within(band).getByText('2 shortlisted')).toBeVisible();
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
    fetchFreePlan.mockResolvedValue(plan({ aiPhoneScreens: { used: 5, allowance: 5 } }));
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
    fetchFreePlan.mockResolvedValue(plan({ aiPhoneScreens: { used: 4, allowance: 5 } }));
    renderPage();
    expect(await screen.findByRole('status')).toHaveTextContent(
      '1 of 5 free AI phone screens left',
    );
  });

  it('warns about CVs in the last fifth, and about openings when they are used up', async () => {
    fetchFreePlan.mockResolvedValue(
      plan({ cvs: { used: 41, allowance: 50 }, jobs: { used: 5, allowance: 5 } }),
    );
    renderPage();

    const notice = await screen.findByRole('status');
    expect(notice).toHaveTextContent('9 of 50 free CVs left');
    expect(notice).toHaveTextContent('All 5 free job openings are used');
    expect(notice).not.toHaveTextContent(/AI phone screens/);
  });

  it('shows no notice while several of each are left', async () => {
    renderPage();
    await screen.findByText(/Candidate 0/);
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });
});
