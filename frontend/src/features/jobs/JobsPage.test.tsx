import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { JobPresenceContext } from '@/features/jobs/jobPresenceContext';
import type { Job } from '@/types';
import { JobsPage } from './JobsPage';

/**
 * Which of two screens this is.
 *
 * **An empty account and a filter that matched nothing are not the same
 * thing**, and only one of them is solved by setting up a first opening. Get
 * this wrong and an HR with forty openings gets "Let's set up your first
 * opening" for mistyping a search — which is the kind of bug that reads as the
 * product having lost their data.
 */

const { fetchJobs } = vi.hoisted(() => ({ fetchJobs: vi.fn() }));
vi.mock('./api', () => ({ fetchJobs }));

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
      <JobPresenceContext value={{ hasJobs: true, report: vi.fn() }}>
        <JobsPage />
      </JobPresenceContext>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  fetchJobs.mockReset();
  fetchJobs.mockResolvedValue({ items: [], nextCursor: null });
});

describe('JobsPage', () => {
  it('sets up the first opening when the account has none', async () => {
    renderPage();

    expect(await screen.findByLabelText(/paste the job description/i)).toBeVisible();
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
});
