import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { paths } from '@/routes/paths';
import type { ApplicationSummary, Job } from '@/types';
import { JobDetailPage } from './JobDetailPage';

/**
 * The candidate list's filters, and the counts above it (T20.2).
 *
 * Two things earn a test here. **The counts come from the API**, over the whole
 * opening — they were added up in the browser from one page, which held only
 * while the free allowance was smaller than a page, and a screen showing twenty
 * rows above a total of four hundred is a contradiction.
 *
 * And **the filters live in the address**, so a refresh keeps them and a
 * filtered list is a link somebody can send to themselves. That is also what
 * makes the list the server's answer to what is in the URL, rather than a
 * second copy of the filter state to keep in step.
 */

const { fetchJob, fetchApplications, fetchApplicationStats, fetchRequirements } = vi.hoisted(
  () => ({
    fetchJob: vi.fn(),
    fetchApplications: vi.fn(),
    fetchApplicationStats: vi.fn(),
    fetchRequirements: vi.fn(),
  }),
);
vi.mock('./api', () => ({
  fetchJob,
  fetchApplications,
  fetchApplicationStats,
  fetchRequirements,
  saveRequirements: vi.fn(),
  uploadCvs: vi.fn(),
}));

const JOB: Job = {
  id: 'job-1',
  title: 'Senior Backend Engineer',
  description: 'Python and PostgreSQL.',
  department: 'Engineering',
  location: 'Pune',
  salaryMinLpa: '18.00',
  salaryMaxLpa: '24.00',
  experience: '5+ years',
  noticePeriod: '30 days',
  jdFileName: null,
  status: 'OPEN',
  requirementsStatus: 'READY',
};

function application(overrides: Partial<ApplicationSummary> = {}): ApplicationSummary {
  return {
    id: 'app-1',
    cvFileName: 'priya-sharma-cv.pdf',
    status: 'SCREENED',
    failureReason: null,
    candidateName: 'Priya Sharma',
    candidateEmail: 'priya@example.test',
    candidatePhoneNumber: '+919820000000',
    decision: 'PASS',
    ...overrides,
  };
}

function renderPage(query = '') {
  render(
    <MemoryRouter initialEntries={[`${paths.jobDetail('job-1')}${query}`]}>
      <Routes>
        <Route path={paths.jobDetail(':jobId')} element={<JobDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

/**
 * Answers for **every** call this page can make, cleared and set before each
 * test rather than cleared after one.
 *
 * Two things conspire otherwise. The cards below the list mount only once the
 * job has resolved, which can be *after* the assertion a test was waiting for;
 * and a file's `afterEach` runs **before** the global `cleanup()` that unmounts
 * the tree. So a mock reset in `afterEach` is still reachable by an effect that
 * React flushes while unmounting — it returns `undefined`, and the page dies on
 * `.then` of nothing.
 *
 * It failed about one run in six, and first showed up in CI on a pull request
 * that changed no frontend code at all. Resetting here, before each test,
 * leaves no window in which a mounted tree can meet a mock with no answer.
 *
 * A test that cares about a particular answer overrides it below.
 */
beforeEach(() => {
  for (const mock of [fetchJob, fetchRequirements, fetchApplications, fetchApplicationStats]) {
    mock.mockReset();
  }
  fetchJob.mockResolvedValue(JOB);
  fetchRequirements.mockResolvedValue({ status: 'READY', requirements: [] });
  fetchApplications.mockResolvedValue({ items: [], nextCursor: null });
  fetchApplicationStats.mockResolvedValue({
    total: 0,
    passed: 0,
    review: 0,
    rejected: 0,
    pending: 0,
  });
});

describe('JobDetailPage', () => {
  it('shows counts for the whole opening, not for the page below them', async () => {
    fetchApplications.mockResolvedValue({ items: [application()], nextCursor: 'cursor-1' });
    fetchApplicationStats.mockResolvedValue({
      total: 412,
      passed: 120,
      review: 80,
      rejected: 200,
      pending: 12,
    });

    renderPage();

    // One row on screen, four hundred on the opening — which is the whole
    // reason these are counted by the API now.
    const total = (await screen.findByText('412')).closest('div')?.parentElement;
    expect(within(total as HTMLElement).getByText('Total')).toBeVisible();
    expect(screen.getByText('120')).toBeVisible();
    expect(screen.getByText('12')).toBeVisible();
  });

  it('reads its filters out of the address, so a refresh keeps them', async () => {
    fetchApplications.mockResolvedValue({ items: [application()], nextCursor: null });
    fetchApplicationStats.mockResolvedValue({
      total: 1,
      passed: 1,
      review: 0,
      rejected: 0,
      pending: 0,
    });

    // Exactly what a reload hands the page back.
    renderPage('?decision=REVIEW&status=SHORTLISTED&q=priya&sort=oldest');

    expect(await screen.findByText('Priya Sharma')).toBeVisible();
    expect(fetchApplications).toHaveBeenCalledWith(
      'job-1',
      expect.objectContaining({
        decision: 'REVIEW',
        status: 'SHORTLISTED',
        search: 'priya',
        sort: 'oldest',
      }),
      expect.any(AbortSignal),
    );
    // And the controls show what the address says, rather than defaults beside
    // a list that was filtered.
    expect(screen.getByRole('button', { name: 'REVIEW' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByLabelText('Search candidates by name or skill')).toHaveValue('priya');
    expect(screen.getByLabelText('Filter candidates by status')).toHaveValue('SHORTLISTED');
  });

  it('ignores a filter value the API would not accept', async () => {
    fetchApplications.mockResolvedValue({ items: [], nextCursor: null });
    fetchApplicationStats.mockResolvedValue({
      total: 0,
      passed: 0,
      review: 0,
      rejected: 0,
      pending: 0,
    });

    // Hand-edited, or a stale link from a version that spelled it differently.
    renderPage('?decision=MAYBE&status=INTERVIEWED');

    expect(await screen.findByText('No candidates yet')).toBeVisible();
    expect(fetchApplications).toHaveBeenCalledWith(
      'job-1',
      expect.objectContaining({ decision: undefined, status: undefined }),
      expect.any(AbortSignal),
    );
  });

  it('puts a chosen filter into the address', async () => {
    fetchApplications.mockResolvedValue({ items: [application()], nextCursor: null });
    fetchApplicationStats.mockResolvedValue({
      total: 1,
      passed: 1,
      review: 0,
      rejected: 0,
      pending: 0,
    });

    renderPage();
    await screen.findByText('Priya Sharma');
    await userEvent.click(screen.getByRole('button', { name: 'REJECT' }));

    // The list is the server's answer to what is in the URL, so the filter has
    // to be written there rather than held beside it.
    await vi.waitFor(() =>
      expect(fetchApplications).toHaveBeenLastCalledWith(
        'job-1',
        expect.objectContaining({ decision: 'REJECT' }),
        expect.any(AbortSignal),
      ),
    );
  });

  it('tells a filter that matched nothing from an opening with no CVs', async () => {
    fetchApplications.mockResolvedValue({ items: [], nextCursor: null });
    fetchApplicationStats.mockResolvedValue({
      total: 40,
      passed: 10,
      review: 10,
      rejected: 20,
      pending: 0,
    });

    renderPage('?decision=PASS&q=nobody');

    // Only one of those two situations is solved by uploading a CV.
    expect(await screen.findByText('No candidates match these filters')).toBeVisible();
    expect(screen.queryByText('No candidates yet')).not.toBeInTheDocument();
  });
});
