import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import type * as ReactRouter from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { Job } from '@/types';
import { CreateJobPage } from './CreateJobPage';

/**
 * The create form, for what it decides: what it sends, where a refusal is
 * shown, and — the one worth arguing about — what happens when the opening
 * saves and the file does not.
 */

const { createJob, uploadJd } = vi.hoisted(() => ({ createJob: vi.fn(), uploadJd: vi.fn() }));
vi.mock('./api', () => ({ createJob, uploadJd }));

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
  salaryMinLpa: '18.00',
  salaryMaxLpa: '24.00',
  experience: null,
  noticePeriod: '30 days',
  jdFileName: null,
  status: 'DRAFT',
  requirementsStatus: 'PENDING',
};

afterEach(() => {
  createJob.mockReset();
  uploadJd.mockReset();
  navigate.mockReset();
});

function renderForm() {
  render(
    <MemoryRouter>
      <CreateJobPage />
    </MemoryRouter>,
  );
}

async function fillAndSubmit({ file }: { file?: File } = {}) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText(/job title/i), 'Senior Backend Engineer');
  await user.type(screen.getByLabelText(/department/i), 'Engineering');
  await user.type(screen.getByLabelText(/salary min/i), '18');
  await user.type(screen.getByLabelText(/salary max/i), '24');
  await user.type(screen.getByLabelText(/^job description$/i), 'Python and PostgreSQL.');
  if (file) await user.upload(screen.getByLabelText(/upload jd document/i), file);
  await user.click(screen.getByRole('button', { name: /save as draft/i }));
}

const A_PDF = () => new File(['%PDF-1.7'], 'jd.pdf', { type: 'application/pdf' });

describe('CreateJobPage', () => {
  it('sends what was typed, and leaves the empty optional fields out', async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();

    await fillAndSubmit();

    await waitFor(() => expect(createJob).toHaveBeenCalled());
    const sent = createJob.mock.calls[0][0];
    expect(sent).toMatchObject({
      title: 'Senior Backend Engineer',
      department: 'Engineering',
      description: 'Python and PostgreSQL.',
      salaryMinLpa: '18',
      salaryMaxLpa: '24',
    });
    // Blank is not an answer, and the API rejects an unknown field — so an
    // untouched optional one is absent rather than an empty string.
    expect(sent).not.toHaveProperty('experience');
    // No status: a new opening is a draft, and the API decides that.
    expect(sent).not.toHaveProperty('status');
  });

  it('goes back to the list, which fetches and so shows the new draft', async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();

    await fillAndSubmit();

    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/jobs'));
  });

  it('puts a refused field next to the field that was refused', async () => {
    createJob.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Request validation failed',
        fieldErrors: [{ field: 'salaryMaxLpa', message: 'must be at least the minimum salary' }],
      }),
    );
    renderForm();

    await fillAndSubmit();

    const field = await screen.findByText('must be at least the minimum salary');
    // Inside the label, so it is read as part of the field rather than as a
    // stray sentence elsewhere on the page.
    expect(field.closest('label')).toHaveTextContent(/salary max/i);
    // And named in the summary, because on this form the field can be off
    // screen by the time the message appears.
    expect(screen.getByText(/check salary max/i)).toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('explains a refusal that belongs to no field', async () => {
    createJob.mockRejectedValue(
      new ApiError({
        status: 403,
        code: 'EMAIL_NOT_VERIFIED',
        message: 'Confirm your email address before creating a job.',
      }),
    );
    renderForm();

    await fillAndSubmit();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Confirm your email address before creating a job.',
    );
  });

  it('uploads the chosen file against the job it just created', async () => {
    createJob.mockResolvedValue(SAVED);
    uploadJd.mockResolvedValue({ ...SAVED, jdFileName: 'jd.pdf' });
    renderForm();

    await fillAndSubmit({ file: A_PDF() });

    await waitFor(() => expect(uploadJd).toHaveBeenCalled());
    expect(uploadJd.mock.calls[0][0]).toBe('job-1');
    expect((uploadJd.mock.calls[0][1] as File).name).toBe('jd.pdf');
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/jobs'));
  });

  it('keeps the saved opening when the file is refused, and says so', async () => {
    // The opening exists — losing everything typed because the attachment was
    // wrong would be the worst possible answer here.
    createJob.mockResolvedValue(SAVED);
    uploadJd.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'UNSUPPORTED_FILE_TYPE',
        message: 'A job description must be a PDF or a Word (.docx) document.',
        fieldErrors: [{ field: 'file', message: 'must be a PDF or a .docx document' }],
      }),
    );
    renderForm();

    await fillAndSubmit({ file: new File(['<html>'], 'jd.pdf', { type: 'application/pdf' }) });

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('The opening was saved, but the file was not attached.');
    expect(alert).toHaveTextContent('must be a PDF or a .docx document');
    // Still on the form: navigating away would hide the fact that the file did
    // not make it.
    expect(navigate).not.toHaveBeenCalled();
  });

  it('says what to do about a file that is too large', async () => {
    createJob.mockResolvedValue(SAVED);
    uploadJd.mockRejectedValue(
      new ApiError({
        status: 413,
        code: 'REQUEST_TOO_LARGE',
        message: 'The request is larger than the 10485760 byte limit.',
      }),
    );
    renderForm();

    await fillAndSubmit({ file: A_PDF() });

    // Not the server's sentence, which counts bytes at somebody who is
    // choosing a file.
    expect(await screen.findByRole('alert')).toHaveTextContent(/too large.*under 10 MB/i);
  });

  it('does not create the job twice while the first request is in flight', async () => {
    createJob.mockImplementation(() => new Promise(() => {}));
    renderForm();

    await fillAndSubmit();

    const button = screen.getByRole('button', { name: /saving/i });
    expect(button).toBeDisabled();
    expect(createJob).toHaveBeenCalledTimes(1);
  });
});
