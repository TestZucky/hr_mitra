import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Job } from '@/types';
import { JobsPage } from './JobsPage';

/**
 * Which of two screens this is, and what the returning one holds.
 *
 * **An empty account and a filter that matched nothing are not the same
 * thing**, and only one of them is solved by setting up a first opening. Get
 * this wrong and an HR with forty openings gets "Let's set up your first
 * opening" for mistyping a search, which is the kind of bug that reads as the
 * product having lost their data.
 */

const { fetchJobs, uploadCvs, createJob, uploadJd, fetchApplicationStats } = vi.hoisted(() => ({
  fetchJobs: vi.fn(),
  uploadCvs: vi.fn(),
  createJob: vi.fn(),
  uploadJd: vi.fn(),
  fetchApplicationStats: vi.fn(),
}));
vi.mock('./api', () => ({ fetchJobs, uploadCvs, createJob, uploadJd, fetchApplicationStats }));

function job(overrides: Partial<Job> = {}): Job {
  return {
    id: 'job-1',
    title: 'Senior Backend Engineer',
    description: 'Python and PostgreSQL.',
    department: 'Engineering',
    location: 'Pune',
    workMode: 'HYBRID',
    country: 'IN',
    currency: 'INR',
    unofferedCountry: null,
    salaryMin: 1800000,
    salaryMax: 2400000,
    salaryPeriod: 'YEAR',
    experience: null,
    noticePeriod: null,
    minMatchPercent: 60,
    maxHikePercent: 30,
    aiCallsEnabled: true,
    needsWorkRights: false,
    sponsorsVisa: false,
    jdFileName: null,
    status: 'OPEN',
    requirementsStatus: 'READY',
    reviewedAt: '2026-09-20T10:00:00Z',
    archivedAt: null,
    ...overrides,
  };
}

function renderPage() {
  render(
    <MemoryRouter>
      <JobsPage />
    </MemoryRouter>,
  );
}

/** Nobody past the AI analysis yet. */
const NO_CALLS = {
  invited: 0,
  attended: 0,
  waiting: 0,
  notAttended: 0,
  callPassed: 0,
  callUnsure: 0,
  callFailed: 0,
  shortlisted: 0,
};

beforeEach(() => {
  fetchJobs.mockReset();
  fetchApplicationStats.mockReset();
  createJob.mockReset();
  fetchJobs.mockResolvedValue({ items: [], nextCursor: null });
  fetchApplicationStats.mockResolvedValue({
    total: 4,
    passed: 1,
    review: 1,
    rejected: 1,
    pending: 1,
    ...NO_CALLS,
  });
});

describe('JobsPage', () => {
  it('sets up the first opening when the account has none', async () => {
    renderPage();

    expect(await screen.findByRole('heading', { name: /create opening/i })).toBeVisible();
    // No list chrome over a screen that is not a list.
    expect(screen.queryByRole('heading', { name: 'Jobs' })).not.toBeInTheDocument();
  });

  it('says a search matched nothing rather than starting over', async () => {
    fetchJobs.mockResolvedValue({ items: [job()], nextCursor: null });
    renderPage();
    await screen.findByText('Senior Backend Engineer');

    fetchJobs.mockResolvedValue({ items: [], nextCursor: null });
    await userEvent.type(screen.getByLabelText(/search jobs/i), 'nobody');

    // An account with openings and a search that found none of them is not an
    // account that has never created one.
    expect(await screen.findByText('No openings match')).toBeVisible();
    expect(screen.queryByLabelText(/paste the job description/i)).not.toBeInTheDocument();
  });

  it('lists the openings once there are some', async () => {
    fetchJobs.mockResolvedValue({ items: [job()], nextCursor: null });

    renderPage();

    expect(await screen.findByText('Senior Backend Engineer')).toBeVisible();
    expect(screen.queryByLabelText(/paste the job description/i)).not.toBeInTheDocument();
  });
  it('lists every opening, with no status tabs to hide two thirds of them', async () => {
    fetchJobs.mockResolvedValue({
      items: [
        job({ id: 'a', title: 'A draft', status: 'DRAFT' }),
        job({ id: 'b', title: 'An open one' }),
      ],
      nextCursor: null,
    });

    renderPage();
    await screen.findByText('A draft');

    // Draft / Open / Closed were three ways to hide most of a list somebody
    // came to look at. The badge on each row says which is which instead.
    expect(screen.queryByRole('tablist')).not.toBeInTheDocument();
    expect(screen.getByText('An open one')).toBeVisible();
    // And the list is asked for without one, so nothing is filtered server-side
    // either.
    expect(fetchJobs).toHaveBeenCalledWith(
      expect.not.objectContaining({ status: expect.anything() }),
      expect.anything(),
    );
  });

  it('leads with the upload, so sending CVs is not four clicks down', async () => {
    fetchJobs.mockResolvedValue({ items: [job()], nextCursor: null });

    renderPage();

    // An opening is created once and then fed CVs for weeks, so the drop zone
    // comes before the list of openings rather than beside or below it.
    const dropZone = await screen.findByLabelText(/choose cvs/i);
    const card = await screen.findByRole('link', { name: /senior backend engineer/i });
    expect(dropZone.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('shows each published opening’s own counts, and none for a draft', async () => {
    fetchJobs.mockResolvedValue({
      items: [
        job({ id: 'a', title: 'A draft', status: 'DRAFT' }),
        job({ id: 'b', title: 'An open one' }),
      ],
      nextCursor: null,
    });

    renderPage();

    const open = await screen.findByRole('link', { name: /an open one/i });
    // 3 of 4 screened, and 1 of those 3 passed, from that opening's stats.
    expect(await within(open).findByText('75%')).toBeVisible();
    expect(within(open).getByText('1 / 3')).toBeVisible();
    // A draft takes no CVs, so its stats are never asked for.
    expect(fetchApplicationStats).toHaveBeenCalledTimes(1);
    expect(fetchApplicationStats).toHaveBeenCalledWith('b', expect.anything());
    const draft = screen.getByRole('link', { name: /a draft/i });
    expect(within(draft).getByText(/not taking cvs yet/i)).toBeVisible();
  });
});
