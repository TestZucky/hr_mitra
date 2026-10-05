import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { paths } from '@/routes/paths';
import type { CandidateSummary } from '@/types';
import { CandidatesPage } from './CandidatesPage';

/**
 * Every candidate, across every opening (T37).
 *
 * What earns a test: **each row says which opening it is in**, including the
 * ones that matched none, which used to have a page of their own, and the
 * opening filter asks the server for exactly what was chosen, "Didn't match
 * any opening" included. The page offers three filters and no more: search,
 * opening and screening decision.
 */

const { fetchCandidates, fetchJobs } = vi.hoisted(() => ({
  fetchCandidates: vi.fn(),
  fetchJobs: vi.fn(),
}));
vi.mock('./api', () => ({
  fetchCandidates,
  NO_OPENING: 'none',
  ATTENTION_PILES: ['SHORTLISTED'],
}));
vi.mock('@/features/jobs/api', () => ({ fetchJobs }));

function candidate(overrides: Partial<CandidateSummary> = {}): CandidateSummary {
  return {
    id: 'app-1',
    cvFileName: 'priya.pdf',
    status: 'SCREENED',
    failureReason: null,
    candidateName: 'Priya Sharma',
    candidateEmail: 'priya@example.test',
    candidatePhoneNumber: null,
    decision: 'PASS',
    reason: null,
    matchPercent: null,
    job: { id: 'job-1', title: 'Senior Backend Engineer' },
    ...overrides,
  };
}

function renderPage(query = '') {
  render(
    <MemoryRouter initialEntries={[`${paths.candidates}${query}`]}>
      <Routes>
        <Route path={paths.candidates} element={<CandidatesPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  fetchCandidates.mockReset();
  fetchJobs.mockReset();
  fetchCandidates.mockResolvedValue({ items: [], nextCursor: null });
  fetchJobs.mockResolvedValue({
    items: [
      { id: 'job-1', title: 'Senior Backend Engineer' },
      { id: 'job-2', title: 'DevOps Engineer' },
    ],
    nextCursor: null,
  });
});

describe('CandidatesPage', () => {
  it('lists every candidate with the opening they are in', async () => {
    fetchCandidates.mockResolvedValue({
      items: [
        candidate(),
        candidate({ id: 'app-2', candidateName: 'Meera Joshi', job: null, decision: 'REJECT' }),
      ],
      nextCursor: null,
    });

    renderPage();

    const priya = (await screen.findByText('Priya Sharma')).closest('tr') as HTMLElement;
    expect(within(priya).getByText('Senior Backend Engineer')).toBeVisible();
    // The one that matched nothing is in the same list, and says so.
    const meera = screen.getByText('Meera Joshi').closest('tr') as HTMLElement;
    expect(within(meera).getByText("Didn't match any opening")).toBeVisible();
  });

  it('asks for one opening, or for the ones that matched none', async () => {
    renderPage();
    const filter = await screen.findByLabelText('Filter candidates by opening');
    await screen.findByRole('option', { name: 'DevOps Engineer' });

    await userEvent.selectOptions(filter, 'DevOps Engineer');
    await vi.waitFor(() =>
      expect(fetchCandidates).toHaveBeenLastCalledWith(
        expect.objectContaining({ opening: 'job-2' }),
        expect.any(AbortSignal),
      ),
    );

    await userEvent.selectOptions(filter, "Didn't match any opening");
    await vi.waitFor(() =>
      expect(fetchCandidates).toHaveBeenLastCalledWith(
        expect.objectContaining({ opening: 'none' }),
        expect.any(AbortSignal),
      ),
    );
  });

  it('names the files sent from the jobs page that were not CVs', async () => {
    fetchCandidates.mockImplementation((query: { status?: string }) =>
      Promise.resolve({
        items:
          query.status === 'NOT_A_CV'
            ? [
                candidate({
                  id: 'app-2',
                  cvFileName: 'offer-letter.pdf',
                  status: 'NOT_A_CV',
                  failureReason: 'This looks like an offer letter, not a CV, so it was skipped.',
                  candidateName: null,
                  decision: null,
                  job: null,
                }),
              ]
            : [candidate({ job: null })],
        nextCursor: null,
      }),
    );

    renderPage('?opening=none');

    expect(await screen.findByText(/Skipped 1 file that was not a CV/)).toBeVisible();
    expect(screen.getByText('offer-letter.pdf')).toHaveAttribute(
      'title',
      'This looks like an offer letter, not a CV, so it was skipped.',
    );
    expect(fetchCandidates).toHaveBeenCalledWith(
      expect.objectContaining({ opening: 'none', status: 'NOT_A_CV' }),
      expect.any(AbortSignal),
    );
  });

  it('reads the opening out of the address, as the candidate page links to it', async () => {
    renderPage('?opening=none');

    await vi.waitFor(() =>
      expect(fetchCandidates).toHaveBeenCalledWith(
        expect.objectContaining({ opening: 'none' }),
        expect.any(AbortSignal),
      ),
    );
    expect(screen.getByLabelText('Filter candidates by opening')).toHaveValue('none');
  });

  it('reads the interview filter out of an overview link, with a chip to clear it', async () => {
    renderPage('?interview=UNSURE');

    await vi.waitFor(() =>
      expect(fetchCandidates).toHaveBeenCalledWith(
        expect.objectContaining({ interview: 'UNSURE' }),
        expect.any(AbortSignal),
      ),
    );
    await userEvent.click(screen.getByRole('button', { name: /interview needs your decision/i }));
    await vi.waitFor(() =>
      expect(fetchCandidates).toHaveBeenLastCalledWith(
        expect.objectContaining({ interview: undefined }),
        expect.any(AbortSignal),
      ),
    );
  });

  it('keeps to active openings from an overview link, with a chip to show the rest', async () => {
    renderPage('?status=SHORTLISTED&active=true');

    await vi.waitFor(() =>
      expect(fetchCandidates).toHaveBeenCalledWith(
        expect.objectContaining({ status: 'SHORTLISTED', active: true }),
        expect.any(AbortSignal),
      ),
    );
    await userEvent.click(
      screen.getByRole('button', { name: /show closed and archived openings too/i }),
    );
    await vi.waitFor(() =>
      expect(fetchCandidates).toHaveBeenLastCalledWith(
        expect.objectContaining({ active: undefined }),
        expect.any(AbortSignal),
      ),
    );
  });

  it('offers search, opening and screening decision, and nothing else', async () => {
    renderPage();
    await screen.findByLabelText('Filter candidates by opening');

    expect(screen.getByLabelText('Search candidates by email or name')).toBeVisible();
    expect(
      screen.getByRole('group', { name: 'Filter candidates by screening decision' }),
    ).toBeVisible();
    expect(screen.queryByLabelText('Filter candidates by stage')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Sort candidates')).not.toBeInTheDocument();
  });

  it('searches by email', async () => {
    renderPage();

    await userEvent.type(
      await screen.findByLabelText('Search candidates by email or name'),
      'priya@example',
    );

    await vi.waitFor(() =>
      expect(fetchCandidates).toHaveBeenLastCalledWith(
        expect.objectContaining({ search: 'priya@example' }),
        expect.any(AbortSignal),
      ),
    );
  });

  it('says there is nobody yet rather than that nothing matched', async () => {
    renderPage();

    expect(await screen.findByText('No candidates yet')).toBeVisible();
    expect(screen.queryByText('No candidates match these filters')).not.toBeInTheDocument();
  });
});
