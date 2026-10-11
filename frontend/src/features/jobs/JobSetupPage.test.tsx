import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { paths } from '@/routes/paths';
import type { Job } from '@/types';
import { JobSetupPage } from './JobSetupPage';

/**
 * A draft made from a JD alone (JD-first, 2026-10-05): it waits while the JD
 * is read, then shows the form filled in from it, and saving sends the form
 * as the HR checked it, without the description the draft already has.
 */

const { fetchJob, reviewJob } = vi.hoisted(() => ({ fetchJob: vi.fn(), reviewJob: vi.fn() }));
vi.mock('./api', () => ({ fetchJob, reviewJob, createJob: vi.fn(), uploadJd: vi.fn() }));

const DRAFT: Job = {
  id: 'job-1',
  title: 'New opening',
  description: 'Home cook in Baner, Pune. Rs 25,000 - 32,000 a month.',
  department: null,
  location: null,
  workMode: null,
  country: 'IN',
  currency: 'INR',
  unofferedCountry: null,
  salaryMin: null,
  salaryMax: null,
  salaryPeriod: null,
  experience: null,
  noticePeriod: null,
  minMatchPercent: 60,
  maxHikePercent: null,
  aiCallsEnabled: true,
  needsWorkRights: false,
  sponsorsVisa: false,
  jdFileName: null,
  status: 'DRAFT',
  requirementsStatus: 'PENDING',
  reviewedAt: null,
  archivedAt: null,
};

const READ: Job = {
  ...DRAFT,
  title: 'Home Cook',
  location: 'Pune, India',
  workMode: 'ONSITE',
  salaryMin: 25_000,
  salaryMax: 32_000,
  salaryPeriod: 'MONTH',
  experience: '3-6 years',
  noticePeriod: '15 days',
  requirementsStatus: 'READY',
};

afterEach(() => {
  fetchJob.mockReset();
  reviewJob.mockReset();
});

function renderSetup() {
  render(
    <MemoryRouter initialEntries={[paths.jobSetup('job-1')]}>
      <Routes>
        <Route path={paths.jobSetup(':jobId')} element={<JobSetupPage />} />
        <Route path={paths.jobDetail(':jobId')} element={<p>The opening</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('JobSetupPage', () => {
  it('waits while the JD is read, then shows its form filled in', async () => {
    fetchJob.mockResolvedValueOnce(DRAFT).mockResolvedValue(READ);
    renderSetup();

    expect(await screen.findByText(/reading your job description/i)).toBeVisible();

    // Asked again on the summary's clock, and filled in once it answers.
    expect(await screen.findByLabelText(/job title/i, {}, { timeout: 4000 })).toHaveValue(
      'Home Cook',
    );
    expect(screen.getByLabelText(/city or town/i)).toHaveValue('Pune');
    expect(screen.getByLabelText('Salary from')).toHaveValue('25000');
    expect(screen.getByText(/filled in from your jd/i).parentElement).toHaveTextContent(
      'job title, work mode, city, salary, experience, notice period',
    );
    // It has its JD: none is asked for again.
    expect(screen.queryByLabelText(/^job description$/i)).toBeNull();
  });

  it('saves the form as checked, without the description', async () => {
    fetchJob.mockResolvedValue(READ);
    reviewJob.mockResolvedValue({ ...READ, reviewedAt: '2026-10-05T10:00:00Z' });
    renderSetup();
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText(/department/i), 'Household Staff');
    await user.click(screen.getByRole('button', { name: /save as draft/i }));

    await waitFor(() => expect(reviewJob).toHaveBeenCalledTimes(1));
    const [jobId, details] = reviewJob.mock.calls[0];
    expect(jobId).toBe('job-1');
    expect(details).toMatchObject({
      title: 'Home Cook',
      department: 'Household Staff',
      workMode: 'ONSITE',
      location: 'Pune, India',
      salaryPeriod: 'MONTH',
      salaryMin: 25_000,
      salaryMax: 32_000,
      experience: '3-6 years',
      noticePeriod: '15 days',
    });
    expect(details).not.toHaveProperty('description');
  });

  it('leaves the title empty when the JD named no role', async () => {
    fetchJob.mockResolvedValue({ ...DRAFT, requirementsStatus: 'FAILED' });
    renderSetup();

    expect(await screen.findByLabelText(/job title/i)).toHaveValue('');
    expect(screen.getByText(/couldn't find the details in your jd/i)).toBeVisible();
  });

  it('says when the JD is for a country we do not offer yet, and keeps the form', async () => {
    fetchJob.mockResolvedValue({ ...READ, location: null, unofferedCountry: 'KE' });
    renderSetup();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'HR Mitra is not available in Kenya yet. We will reach out to you as soon as it is.',
    );
    expect(screen.getByLabelText(/job title/i)).toHaveValue('Home Cook');
  });

  it('sends a reviewed opening to its own page', async () => {
    fetchJob.mockResolvedValue({ ...READ, reviewedAt: '2026-10-05T10:00:00Z' });
    renderSetup();

    expect(await screen.findByText('The opening')).toBeVisible();
  });
});
