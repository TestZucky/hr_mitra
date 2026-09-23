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
 * Two things earn a test. **The batch goes to the opening that is showing** —
 * a picker that sends a folder of CVs somewhere other than the name on it is
 * the worst bug this screen could have, and it would look like nothing went
 * wrong. And **changing the opening keeps the files**: they are the HR's, the
 * destination is a separate decision, and a dropdown that emptied the list
 * would punish getting it wrong once.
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
  it('sends the batch to the opening that is showing', async () => {
    renderPanel({
      jobs: [
        job({ id: 'job-1', title: 'Senior Backend Engineer' }),
        job({ id: 'job-2', title: 'Data Analyst' }),
      ],
    });

    await userEvent.selectOptions(screen.getByLabelText(/uploading for/i), 'job-2');
    await userEvent.upload(screen.getByLabelText(/choose cvs/i), A_CV());
    await userEvent.click(screen.getByRole('button', { name: /upload 1 cv/i }));

    // A folder of CVs landing on the wrong opening looks like nothing went
    // wrong at all, which is what makes it worth a test.
    expect(uploadCvs).toHaveBeenCalledWith('job-2', [expect.any(File)]);
  });

  it('starts on the newest opening, so the usual case is no clicks', () => {
    // `useUploadTargets` keeps the API's order, newest first, and the opening
    // somebody is hiring for is nearly always the one they just made.
    renderPanel({
      jobs: [job({ id: 'newest', title: 'Newest' }), job({ id: 'older', title: 'Older' })],
    });

    expect(screen.getByLabelText(/uploading for/i)).toHaveValue('newest');
  });

  it('keeps the chosen files when the opening changes', async () => {
    renderPanel({ jobs: [job({ id: 'job-1' }), job({ id: 'job-2', title: 'Data Analyst' })] });

    await userEvent.upload(screen.getByLabelText(/choose cvs/i), A_CV());
    expect(screen.getByText('priya.pdf')).toBeVisible();

    await userEvent.selectOptions(screen.getByLabelText(/uploading for/i), 'job-2');

    expect(screen.getByText('priya.pdf')).toBeVisible();
  });

  it('says there is nowhere to send them rather than offering a dead dropdown', () => {
    // Closed and archived openings are refused by the API with a 409, so
    // listing them would be a choice whose only outcome is a refusal.
    renderPanel({ jobs: [] });

    expect(screen.getByText('Nowhere to send CVs yet')).toBeVisible();
    expect(screen.queryByLabelText(/uploading for/i)).not.toBeInTheDocument();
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
