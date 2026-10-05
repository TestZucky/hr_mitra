import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import type * as ReactRouter from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { paths } from '@/routes/paths';
import type { Job } from '@/types';
import { FirstRun } from './FirstRun';

/**
 * The screen an account sees exactly once.
 *
 * The form itself is `OpeningForm`, tested through `CreateJobPage`, what is
 * worth protecting here is that this screen **is** that form. It used to take
 * half an answer and hand it to a form on another page, and the way that broke
 * was silent: the screen still looked right while making people describe the
 * role twice.
 */

const { createJob, uploadJd } = vi.hoisted(() => ({ createJob: vi.fn(), uploadJd: vi.fn() }));
vi.mock('../api', () => ({ createJob, uploadJd }));

const navigate = vi.fn();
vi.mock('react-router', async () => ({
  ...(await vi.importActual<typeof ReactRouter>('react-router')),
  useNavigate: () => navigate,
}));

const SAVED: Job = {
  id: 'job-1',
  title: 'Senior Backend Engineer',
  description: 'Python and PostgreSQL.',
  department: 'Engineering',
  location: 'Pune',
  workMode: 'HYBRID',
  salaryMin: 1800000,
  salaryMax: 2400000,
  salaryPeriod: 'YEAR',
  experience: null,
  noticePeriod: '30 days',
  minMatchPercent: 60,
  maxHikePercent: 30,
  aiCallsEnabled: true,
  aiCallLimit: null,
  jdFileName: null,
  status: 'DRAFT',
  requirementsStatus: 'PENDING',
  archivedAt: null,
};

afterEach(() => {
  createJob.mockReset();
  uploadJd.mockReset();
  navigate.mockReset();
});

function renderFirstRun() {
  render(
    <MemoryRouter initialEntries={[paths.jobs]}>
      <FirstRun />
    </MemoryRouter>,
  );
}

describe('FirstRun', () => {
  it('creates the opening here, then opens it for review', async () => {
    createJob.mockResolvedValue(SAVED);
    renderFirstRun();

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/job title/i), 'Senior Backend Engineer');
    await user.type(screen.getByLabelText(/department/i), 'Engineering');
    await user.click(screen.getByRole('combobox', { name: /work mode/i }));
    await user.click(screen.getByRole('option', { name: 'On-site' }));
    await user.type(screen.getByLabelText(/city or town/i), 'Indore');
    await user.type(screen.getByLabelText(/city or town/i), 'Indore');
    await user.type(screen.getByLabelText(/salary from/i), '18');
    await user.type(screen.getByLabelText(/salary to/i), '24');
    await user.upload(
      screen.getByLabelText(/job description document/i),
      new File(['%PDF-1.7'], 'jd.pdf', { type: 'application/pdf' }),
    );
    await user.click(screen.getByRole('button', { name: /continue/i }));

    // No handoff to a second form: the opening exists by the time this screen
    // is done with.
    await waitFor(() =>
      expect(createJob).toHaveBeenCalledWith(
        expect.objectContaining({ title: 'Senior Backend Engineer' }),
      ),
    );
    expect(await screen.findByText(/your opening is live/i)).toBeVisible();

    // On to the draft with its review open, as from `/jobs/new` (T36).
    await waitFor(
      () => expect(navigate).toHaveBeenCalledWith(`/jobs/${SAVED.id}`, { state: { review: true } }),
      { timeout: 4000 },
    );
  });

  it('is one box with one thing to do in it', () => {
    renderFirstRun();

    expect(screen.getByRole('heading', { name: 'Create opening' })).toBeVisible();
    // One button and no links. A second way to start, on the screen where
    // somebody has not yet made the first, is a choice nobody asked for.
    expect(screen.getAllByRole('button', { name: /continue/i })).toHaveLength(1);
    expect(screen.queryAllByRole('link')).toHaveLength(0);
  });

  it('takes the job description as a document and nothing else', () => {
    renderFirstRun();

    // No paste box and no "or" beside it: one field, one answer. `/jobs/new`
    // is where the pasted half still lives.
    expect(screen.getByLabelText(/job description document/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/^job description$/i)).toBeNull();
  });

  it('says which half is missing when nothing is attached', async () => {
    renderFirstRun();

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/job title/i), 'Senior Backend Engineer');
    await user.type(screen.getByLabelText(/department/i), 'Engineering');
    await user.type(screen.getByLabelText(/city or town/i), 'Indore');
    await user.type(screen.getByLabelText(/city or town/i), 'Indore');
    await user.type(screen.getByLabelText(/salary from/i), '18');
    await user.type(screen.getByLabelText(/salary to/i), '24');
    await user.click(screen.getByRole('button', { name: /continue/i }));

    // Not "paste it, or attach it", there is nothing here to paste into.
    expect(await screen.findByText(/attach the job description document/i)).toBeInTheDocument();
    expect(createJob).not.toHaveBeenCalled();
  });
});
