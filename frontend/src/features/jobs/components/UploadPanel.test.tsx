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
 * One thing earns a test above all: **the batch goes to no opening** (T35.1).
 * The server matches each CV to the opening it fits best; a card that quietly
 * sent them to the newest one would put a folder of CVs in the wrong place and
 * look like nothing went wrong at all.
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

function renderPanel(targets: Partial<UploadTargets> & { jobs: Job[] }) {
  render(
    <MemoryRouter>
      <UploadPanel targets={{ isLoading: false, ...targets }} />
    </MemoryRouter>,
  );
}

const A_CV = () => new File(['%PDF-1.7'], 'priya.pdf', { type: 'application/pdf' });

beforeEach(() => {
  uploadCvs.mockReset();
  uploadCvs.mockResolvedValue({ accepted: [{ index: 0, fileName: 'priya.pdf' }], rejected: [] });
});

describe('UploadPanel', () => {
  it('sends the batch to no opening, and names none', async () => {
    renderPanel({
      jobs: [
        job({ id: 'newest', title: 'Staff Platform Engineer' }),
        job({ id: 'older', title: 'Data Analyst' }),
      ],
    });

    // No "For Staff Platform Engineer": with several openings the newest was
    // wrong as often as it was right.
    expect(screen.queryByText(/for staff platform engineer/i)).not.toBeInTheDocument();

    await userEvent.upload(screen.getByLabelText(/choose cvs/i), A_CV());
    await userEvent.click(screen.getByRole('button', { name: /upload 1 cv/i }));

    expect(uploadCvs).toHaveBeenCalledWith(null, [expect.any(File)]);
  });

  it('asks nothing about where the CVs are going', () => {
    renderPanel({ jobs: [job({ id: 'job-1' }), job({ id: 'job-2', title: 'Data Analyst' })] });

    // The dropdown's own default was right nearly every time, which makes it a
    // question nobody was asking. An older opening is loaded from its own page.
    expect(screen.queryByLabelText(/uploading for/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument();
  });

  it('shows the upload but will not take CVs until an opening is recruiting', async () => {
    // Every CV would come back "didn't match" with nothing to match it to. The
    // card is still there, as it will be, just not usable, and it says why.
    renderPanel({ jobs: [] });

    expect(screen.getByText('Add candidate CVs')).toBeVisible();
    const choose = screen.getByRole('button', { name: /choose files/i });
    expect(choose).toBeDisabled();
    expect(choose).toHaveAccessibleDescription('Publish at least 1 job opening to add CVs');

    await userEvent.upload(screen.getByLabelText(/choose cvs/i), A_CV());
    expect(screen.queryByText('priya.pdf')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /upload 1 cv/i })).not.toBeInTheDocument();
  });

  it('waits rather than claiming the account has no openings', () => {
    // An account whose request has not come back is not an account with
    // nothing in it.
    renderPanel({ jobs: [], isLoading: true });

    expect(screen.getByText('Loading openings…')).toBeVisible();
    expect(screen.queryByText('Add candidate CVs')).not.toBeInTheDocument();
  });
});
