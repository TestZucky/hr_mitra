import { render, screen } from '@testing-library/react';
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
 * opening" for mistyping a search — which is the kind of bug that reads as the
 * product having lost their data.
 */

const { fetchJobs, uploadCvs, createJob, uploadJd, fetchUnmatchedStats } = vi.hoisted(() => ({
  fetchJobs: vi.fn(),
  uploadCvs: vi.fn(),
  createJob: vi.fn(),
  uploadJd: vi.fn(),
  fetchUnmatchedStats: vi.fn(),
}));
vi.mock('./api', () => ({ fetchJobs, uploadCvs, createJob, uploadJd, fetchUnmatchedStats }));

function job(overrides: Partial<Job> = {}): Job {
  return {
    id: 'job-1',
    title: 'Senior Backend Engineer',
    description: 'Python and PostgreSQL.',
    department: 'Engineering',
    location: 'Pune',
    salaryMinLpa: '18.00',
    salaryMaxLpa: '24.00',
    experience: null,
    noticePeriod: null,
    jdFileName: null,
    status: 'OPEN',
    requirementsStatus: 'READY',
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

beforeEach(() => {
  fetchJobs.mockReset();
  createJob.mockReset();
  fetchJobs.mockResolvedValue({ items: [], nextCursor: null });
  fetchUnmatchedStats.mockReset();
  fetchUnmatchedStats.mockResolvedValue(unmatched(0));
});

function unmatched(total: number) {
  return { total, passed: 0, review: 0, rejected: total, pending: 0 };
}

describe('JobsPage', () => {
  it('sets up the first opening when the account has none', async () => {
    renderPage();

    expect(await screen.findByRole('heading', { name: /create opening/i })).toBeVisible();
    // No list chrome over a screen that is not a list.
    expect(screen.queryByRole('heading', { name: 'Jobs' })).not.toBeInTheDocument();
  });

  it('links to the CVs that matched no opening, with how many', async () => {
    fetchJobs.mockResolvedValue({ items: [job()], nextCursor: null });
    fetchUnmatchedStats.mockResolvedValue(unmatched(3));

    renderPage();

    expect(
      await screen.findByRole('link', { name: "Didn't match any opening (3)" }),
    ).toHaveAttribute('href', '/jobs/unmatched');
  });

  it('shows no such link while every CV has found an opening', async () => {
    fetchJobs.mockResolvedValue({ items: [job()], nextCursor: null });

    renderPage();

    await screen.findByText('Senior Backend Engineer');
    expect(screen.queryByRole('link', { name: /didn't match/i })).not.toBeInTheDocument();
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
    const table = screen.getByRole('table');
    expect(dropZone.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('offers the first opening as somewhere to send CVs the moment it exists', async () => {
    // The upload keeps its own list of openings, asked for once. On a first
    // run that answer is "none", and nothing used to ask again — so creating
    // the first opening left "Nowhere to send CVs yet" sitting above a table
    // with that very opening in it.
    const created = job({ id: 'job-1', title: 'Staff Platform Engineer', status: 'DRAFT' });
    createJob.mockResolvedValue(created);
    renderPage();

    await screen.findByRole('heading', { name: 'Create opening' });
    fetchJobs.mockResolvedValue({ items: [created], nextCursor: null });

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/job title/i), 'Staff Platform Engineer');
    await user.type(screen.getByLabelText(/department/i), 'Engineering');
    await user.type(screen.getByLabelText(/salary from/i), '30');
    await user.type(screen.getByLabelText(/salary to/i), '44');
    await user.upload(
      screen.getByLabelText(/job description document/i),
      new File(['%PDF-1.7'], 'jd.pdf', { type: 'application/pdf' }),
    );
    await user.click(screen.getByRole('button', { name: /continue/i }));

    expect(
      await screen.findByLabelText(/choose cvs/i, undefined, { timeout: 4000 }),
    ).toBeInTheDocument();
    expect(screen.queryByText('Nowhere to send CVs yet')).not.toBeInTheDocument();
  });
});
