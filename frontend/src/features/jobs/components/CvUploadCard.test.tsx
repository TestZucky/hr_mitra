import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { CvUploadCard } from './CvUploadCard';

/**
 * What the card *says* about each file, which is the whole of this screen.
 *
 * An HR who dropped a folder on an opening has one question, what happened to
 * my CVs, and a batch where one file was a screenshot has two answers, not
 * one. So: every file gets a row, a refused row carries the server's own
 * reason, and a refused row is not something the next upload sends again.
 *
 * The 403 over the free allowance gets its own test because it is the one
 * refusal that costs money to get wrong: it has to reach the HR as the sentence
 * the server wrote, which says how many they have left.
 */

const { uploadCvs, fetchUploadProgress, fetchFreePlan } = vi.hoisted(() => ({
  uploadCvs: vi.fn(),
  fetchUploadProgress: vi.fn(),
  fetchFreePlan: vi.fn(),
}));
vi.mock('../api', () => ({ uploadCvs, fetchUploadProgress }));
vi.mock('@/features/plan/api', () => ({ fetchFreePlan }));

function freePlan(cvsUsed: number) {
  return {
    cvs: { used: cvsUsed, allowance: 50 },
    jobs: { used: 0, allowance: 5 },
    aiPhoneScreens: { used: 0, allowance: 5 },
  };
}

function cv(name: string): File {
  return new File(['%PDF-1.7'], name, { type: 'application/pdf' });
}

beforeEach(() => {
  fetchFreePlan.mockResolvedValue(freePlan(0));
  fetchUploadProgress.mockResolvedValue({ total: 1, done: 0 });
});
afterEach(() => {
  uploadCvs.mockReset();
  fetchUploadProgress.mockReset();
  fetchFreePlan.mockReset();
});

async function choose(files: File[]): Promise<void> {
  await userEvent.upload(screen.getByLabelText('Choose CVs'), files);
}

function row(name: string): HTMLElement {
  return screen.getByText(name).closest('li') as HTMLElement;
}

describe('CvUploadCard', () => {
  it('lists every chosen file before anything is sent', async () => {
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });

    await choose([cv('priya.pdf'), cv('rahul.pdf')]);

    expect(within(row('priya.pdf')).getByText('Ready to send')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Upload 2 CVs' })).toBeEnabled();
    expect(uploadCvs).not.toHaveBeenCalled();
  });

  it('offers no folder picker, so the browser never asks whether to trust the site', () => {
    // A `webkitdirectory` input makes Chrome ask "Upload N files to this
    // site? Only do this if you trust the site." Dragging a folder in, or
    // select-all in the file dialog, asks nothing.
    const { container } = render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, {
      wrapper: MemoryRouter,
    });

    expect(container.querySelector('input[webkitdirectory]')).toBeNull();
    expect(screen.queryByRole('button', { name: /folder/i })).not.toBeInTheDocument();
    expect(screen.getByText(/Whole folder\? Open it in Choose files and press/)).toBeVisible();
  });

  it('says what became of each file, in the words the server sent', async () => {
    uploadCvs.mockResolvedValue({
      accepted: [{ index: 0, fileName: 'priya.pdf', applicationId: 'a1', status: 'UPLOADED' }],
      rejected: [
        {
          index: 1,
          fileName: 'notes.pdf',
          code: 'UNSUPPORTED_FILE_TYPE',
          message: 'A CV must be a PDF or a Word (.docx) document.',
        },
      ],
    });
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });

    await choose([cv('priya.pdf'), cv('notes.pdf')]);
    await userEvent.click(screen.getByRole('button', { name: 'Upload 2 CVs' }));

    // The added CV is counted by the progress line, the refused one keeps its row.
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Analysing CV: 0 of 1 done'),
    );
    expect(screen.queryByText('priya.pdf')).not.toBeInTheDocument();
    expect(
      within(row('notes.pdf')).getByText('A CV must be a PDF or a Word (.docx) document.'),
    ).toBeInTheDocument();
  });

  it('follows the added CVs until every one is analysed, and says the page can be left', async () => {
    uploadCvs.mockResolvedValue({
      accepted: [
        { index: 0, fileName: 'priya.pdf', applicationId: 'a1', status: 'UPLOADED' },
        { index: 1, fileName: 'rahul.pdf', applicationId: 'a2', status: 'UPLOADED' },
      ],
      rejected: [],
    });
    fetchUploadProgress.mockResolvedValue({ total: 2, done: 1 });
    render(<CvUploadCard jobId={null} />, { wrapper: MemoryRouter });

    await choose([cv('priya.pdf'), cv('rahul.pdf')]);
    await userEvent.click(screen.getByRole('button', { name: 'Upload 2 CVs' }));

    const status = await screen.findByRole('status');
    await waitFor(() => expect(status).toHaveTextContent('Analysing CVs: 1 of 2 done'));
    expect(status).toHaveTextContent(/you can leave this page/i);
    expect(fetchUploadProgress).toHaveBeenCalledWith(['a1', 'a2'], expect.anything());

    // The next poll finds the worker done with both.
    fetchUploadProgress.mockResolvedValue({ total: 2, done: 2 });
    await waitFor(() => expect(status).toHaveTextContent('All 2 CVs analysed'), {
      timeout: 6000,
    });
    await userEvent.click(screen.getByRole('button', { name: 'Done' }));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  }, 10000);

  it('does not offer to send a file the server has already refused', async () => {
    uploadCvs.mockResolvedValue({
      accepted: [],
      rejected: [
        {
          index: 0,
          fileName: 'priya.pdf',
          code: 'DUPLICATE_FILE',
          message: 'This CV has already been sent to this opening.',
        },
      ],
    });
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });

    await choose([cv('priya.pdf')]);
    await userEvent.click(screen.getByRole('button', { name: 'Upload 1 CV' }));

    // Sending it again is the same answer, so there is nothing left to send and
    // no button offering to. The way out is to remove it, which the row offers.
    await waitFor(() =>
      expect(
        within(row('priya.pdf')).getByText('This CV has already been sent to this opening.'),
      ).toBeInTheDocument(),
    );
    expect(screen.queryByRole('button', { name: /^Upload / })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Remove priya.pdf' })).toBeInTheDocument();
  });

  it('offers to send again only the files a failed request never answered for', async () => {
    uploadCvs.mockResolvedValue({
      accepted: [{ index: 0, fileName: 'priya.pdf', applicationId: 'a1', status: 'UPLOADED' }],
      rejected: [],
    });
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });
    await choose([cv('priya.pdf')]);
    await userEvent.click(screen.getByRole('button', { name: 'Upload 1 CV' }));
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('0 of 1 done'));

    uploadCvs.mockRejectedValue(
      new ApiError({ status: 0, code: 'NETWORK_FAILURE', message: 'Could not reach the server.' }),
    );
    await choose([cv('rahul.pdf')]);
    await userEvent.click(screen.getByRole('button', { name: 'Upload 1 CV' }));

    // The reason is said once, above the list, not copied onto every row it
    // applies to, which for a hundred CVs would bury it.
    await waitFor(() => expect(screen.getByText('Could not reach the server.')).toBeVisible());
    expect(within(row('rahul.pdf')).getByText('Not sent')).toBeInTheDocument();
    // The added CV is not sent a second time, it would come back a duplicate.
    expect(uploadCvs).toHaveBeenLastCalledWith('job-1', [
      expect.objectContaining({ name: 'rahul.pdf' }),
    ]);
    expect(screen.getByRole('button', { name: 'Upload 1 CV' })).toBeEnabled();
  });

  it('shows the free-allowance refusal as the server worded it, with no reference', async () => {
    uploadCvs.mockRejectedValue(
      new ApiError({
        status: 403,
        code: 'FREE_ALLOWANCE_EXHAUSTED',
        message: 'You have 1 free CV left and this batch has 2. Remove 1 and upload again.',
        traceId: 'abc123',
      }),
    );
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });

    await choose([cv('a.pdf'), cv('b.pdf')]);
    await userEvent.click(screen.getByRole('button', { name: 'Upload 2 CVs' }));

    // The count of what is left is the actionable part, and only the server
    // knows it, so it is repeated rather than replaced with a generic line.
    await waitFor(() =>
      expect(
        screen.getByText(
          /You have 1 free CV left and this batch has 2\. Remove 1 and upload again\./,
        ),
      ).toBeInTheDocument(),
    );
    expect(screen.getByRole('link', { name: /paid plan/i })).toHaveAttribute(
      'href',
      '/contact?topic=BILLING',
    );
    // A limit, not a fault: nothing to quote to support.
    expect(screen.queryByText('abc123')).not.toBeInTheDocument();
  });

  it('says how many free CVs are left before anything is picked', async () => {
    fetchFreePlan.mockResolvedValue(freePlan(12));
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });

    expect(await screen.findByText('38 of 50 free CVs left')).toBeInTheDocument();
  });

  it('says how many free AI phone screens are left, and when they are used up', async () => {
    fetchFreePlan.mockResolvedValue({ ...freePlan(0), aiPhoneScreens: { used: 2, allowance: 5 } });
    const { unmount } = render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, {
      wrapper: MemoryRouter,
    });
    expect(await screen.findByText('3 of 5 free AI phone screens left')).toBeInTheDocument();
    unmount();

    fetchFreePlan.mockResolvedValue({ ...freePlan(0), aiPhoneScreens: { used: 5, allowance: 5 } });
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });
    expect(
      await screen.findByText(/All 5 free AI phone screens are used, so candidates who pass/),
    ).toBeInTheDocument();
  });

  it('points to a paid plan once every free CV is used', async () => {
    fetchFreePlan.mockResolvedValue(freePlan(50));
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });

    expect(await screen.findByText(/All 50 free CVs are used/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /paid plan/i })).toHaveAttribute(
      'href',
      '/contact?topic=BILLING',
    );
  });

  it('asks again how many are left once a batch has landed', async () => {
    uploadCvs.mockResolvedValue({ accepted: [], rejected: [] });
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });
    await screen.findByText('50 of 50 free CVs left');
    fetchFreePlan.mockResolvedValue(freePlan(1));

    await choose([cv('a.pdf')]);
    await userEvent.click(screen.getByRole('button', { name: 'Upload 1 CV' }));

    expect(await screen.findByText('49 of 50 free CVs left')).toBeInTheDocument();
  });

  it('refuses more files than one request may carry, before sending any', async () => {
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });

    await choose(Array.from({ length: 101 }, (_, index) => cv(`cv-${index}.pdf`)));

    expect(screen.getByText(/at most 100 CVs at a time/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Upload 101 CVs' })).toBeDisabled();
    expect(uploadCvs).not.toHaveBeenCalled();
  });

  it('offers nothing on a closed opening', () => {
    render(<CvUploadCard jobId="job-1" jobStatus="CLOSED" />, { wrapper: MemoryRouter });

    expect(
      screen.getByText('This opening is closed, so it takes no more CVs.'),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText('Choose CVs')).not.toBeInTheDocument();
  });

  it.each([
    ['DRAFT', 'Publish this opening to start sending CVs to it.'],
    ['HOLD', 'This opening is paused. Resume it to send more CVs.'],
  ] as const)('offers nothing on an opening that is not recruiting (%s)', (status, reason) => {
    render(<CvUploadCard jobId="job-1" jobStatus={status} />, { wrapper: MemoryRouter });

    expect(screen.getByText(reason)).toBeInTheDocument();
    expect(screen.queryByLabelText('Choose CVs')).not.toBeInTheDocument();
  });

  it('drops a file the HR changed their mind about', async () => {
    render(<CvUploadCard jobId="job-1" jobStatus="OPEN" />, { wrapper: MemoryRouter });
    await choose([cv('priya.pdf'), cv('rahul.pdf')]);

    await userEvent.click(screen.getByRole('button', { name: 'Remove priya.pdf' }));

    expect(screen.queryByText('priya.pdf')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Upload 1 CV' })).toBeInTheDocument();
  });
});
