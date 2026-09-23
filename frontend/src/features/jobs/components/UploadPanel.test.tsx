import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Job } from '@/types';
import type { UploadTargets } from '../useUploadTargets';
import { UploadPanel } from './UploadPanel';

/**
 * Sending CVs from the jobs list, without opening an opening first.
 *
 * One thing earns a test above all: **the batch goes to the opening the card
 * names.** There is no picker any more — it is always the newest opening — so
 * the name in the card and the id in the request are two separate pieces of
 * code saying the same thing, and a folder of CVs landing on the wrong opening
 * would look like nothing went wrong at all.
 */

const { uploadCvs } = vi.hoisted(() => ({ uploadCvs: vi.fn() }));
vi.mock('../api', () => ({ uploadCvs }));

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

function renderPanel(targets: Partial<UploadTargets> & { jobs: Job[] }) {
  render(
    <MemoryRouter>
      <UploadPanel targets={{ isLoading: false, refresh: vi.fn(), ...targets }} />
    </MemoryRouter>,
  );
}

const A_CV = () => new File(['%PDF-1.7'], 'priya.pdf', { type: 'application/pdf' });

beforeEach(() => {
  uploadCvs.mockReset();
  uploadCvs.mockResolvedValue({ accepted: [{ index: 0, fileName: 'priya.pdf' }], rejected: [] });
});

describe('UploadPanel', () => {
  it('sends the batch to the newest opening, which is the one it names', async () => {
    // `useUploadTargets` keeps the API's order, newest first, and the opening
    // somebody is hiring for is nearly always the one they just made.
    renderPanel({
      jobs: [
        job({ id: 'newest', title: 'Staff Platform Engineer' }),
        job({ id: 'older', title: 'Data Analyst' }),
      ],
    });

    expect(screen.getByText(/for Staff Platform Engineer/i)).toBeVisible();

    await userEvent.upload(screen.getByLabelText(/choose cvs/i), A_CV());
    await userEvent.click(screen.getByRole('button', { name: /upload 1 cv/i }));

    // The name on the card and the id in the request have to be the same
    // opening: a folder landing on the wrong one looks like nothing happened.
    expect(uploadCvs).toHaveBeenCalledWith('newest', [expect.any(File)]);
  });

  it('asks nothing about where the CVs are going', () => {
    renderPanel({ jobs: [job({ id: 'job-1' }), job({ id: 'job-2', title: 'Data Analyst' })] });

    // The dropdown's own default was right nearly every time, which makes it a
    // question nobody was asking. An older opening is loaded from its own page.
    expect(screen.queryByLabelText(/uploading for/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument();
  });

  it('says there is nowhere to send them rather than offering a dead drop zone', () => {
    // Closed and archived openings are refused by the API with a 409, so
    // listing them would be a choice whose only outcome is a refusal.
    renderPanel({ jobs: [] });

    expect(screen.getByText('Nowhere to send CVs yet')).toBeVisible();
    expect(screen.queryByLabelText(/choose cvs/i)).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: /create opening/i })).toBeVisible();
  });

  it('waits rather than claiming the account has no openings', () => {
    // An account whose request has not come back is not an account with
    // nothing in it.
    renderPanel({ jobs: [], isLoading: true });

    expect(screen.getByText('Loading openings…')).toBeVisible();
    expect(screen.queryByText('Nowhere to send CVs yet')).not.toBeInTheDocument();
  });
  it('offers the way through to the results once a batch has landed', async () => {
    renderPanel({ jobs: [job({ id: 'job-1' })] });

    await userEvent.upload(screen.getByLabelText(/choose cvs/i), A_CV());
    await userEvent.click(screen.getByRole('button', { name: /upload 1 cv/i }));

    // The candidate list is not on this screen, and somebody who has just sent
    // thirty CVs is going to look at them.
    const link = await screen.findByRole('link', { name: /see candidates/i });
    expect(link).toHaveAttribute('href', '/jobs/job-1');
  });
});
