import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { paths } from '@/routes/paths';
import type { Job } from '@/types';
import { ArchivedJobsPage } from './ArchivedJobsPage';

/**
 * The archive is what makes "delete this job" an honest offer, so the two
 * things worth protecting here are that it asks for the *archived* list, one
 * wrong flag and this page shows the live openings and invites somebody to
 * "restore" them, and that restoring one lands on the opening itself.
 */

const { fetchJobs, restoreJob } = vi.hoisted(() => ({
  fetchJobs: vi.fn(),
  restoreJob: vi.fn(),
}));
vi.mock('./api', () => ({ fetchJobs, restoreJob }));

const JOB: Job = {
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
  experience: '5+ years',
  noticePeriod: '30 days',
  minMatchPercent: 60,
  maxHikePercent: 30,
  aiCallsEnabled: true,
  needsWorkRights: false,
  sponsorsVisa: false,
  jdFileName: null,
  status: 'CLOSED',
  requirementsStatus: 'READY',
  reviewedAt: '2026-09-20T10:00:00Z',
  archivedAt: '2026-09-20T09:00:00Z',
};

function renderPage() {
  render(
    <MemoryRouter initialEntries={[paths.archivedJobs]}>
      <Routes>
        <Route path={paths.archivedJobs} element={<ArchivedJobsPage />} />
        <Route path={paths.jobDetail(':jobId')} element={<div>The opening</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  fetchJobs.mockReset();
  restoreJob.mockReset();
  fetchJobs.mockResolvedValue({ items: [JOB], nextCursor: null });
  restoreJob.mockResolvedValue({ ...JOB, archivedAt: null });
});

describe('ArchivedJobsPage', () => {
  it('asks for the archived list, never the live one', async () => {
    renderPage();

    expect(await screen.findByText('Senior Backend Engineer')).toBeVisible();
    expect(fetchJobs).toHaveBeenCalledWith(
      expect.objectContaining({ archived: true }),
      expect.anything(),
    );
  });

  it('restores an opening and goes straight to it', async () => {
    renderPage();

    await userEvent.click(await screen.findByRole('button', { name: 'Restore' }));

    await vi.waitFor(() => expect(restoreJob).toHaveBeenCalledWith('job-1'));
    // Somebody restoring an opening is about to work on it; leaving them on the
    // list it has just left costs a second click to find it again.
    expect(await screen.findByText('The opening')).toBeVisible();
  });

  it('says the archive is empty rather than showing a bare table', async () => {
    fetchJobs.mockResolvedValue({ items: [], nextCursor: null });

    renderPage();

    expect(await screen.findByText('Nothing archived')).toBeVisible();
  });
});
