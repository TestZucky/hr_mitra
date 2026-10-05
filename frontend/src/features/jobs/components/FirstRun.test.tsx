import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import type * as ReactRouter from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import { FirstRun } from './FirstRun';

/**
 * The screen an account sees exactly once: the job description and nothing
 * else (JD-first, 2026-10-05). A document or a few typed lines open a draft,
 * and the form comes back filled in on the setup page, so the HR describes
 * the role once, not twice.
 */

const { createDraft } = vi.hoisted(() => ({ createDraft: vi.fn() }));
vi.mock('../api', () => ({ createDraft }));

const navigate = vi.fn();
vi.mock('react-router', async () => ({
  ...(await vi.importActual<typeof ReactRouter>('react-router')),
  useNavigate: () => navigate,
}));

afterEach(() => {
  createDraft.mockReset();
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
  it('opens a draft from the document, then goes to check its details', async () => {
    createDraft.mockResolvedValue({ id: 'job-1' });
    renderFirstRun();
    const user = userEvent.setup();
    const jd = new File(['%PDF-1.7'], 'jd.pdf', { type: 'application/pdf' });

    await user.upload(screen.getByLabelText(/job description document/i), jd);
    await user.click(screen.getByRole('button', { name: /continue/i }));

    await waitFor(() => expect(createDraft).toHaveBeenCalledWith({ file: jd }));
    expect(navigate).toHaveBeenCalledWith(paths.jobSetup('job-1'));
  });

  it('takes a few typed lines as well as a document', async () => {
    createDraft.mockResolvedValue({ id: 'job-1' });
    renderFirstRun();
    const user = userEvent.setup();

    await user.type(
      screen.getByLabelText(/^job description$/i),
      '  Need a driver in Indore, 18k a month.  ',
    );
    await user.click(screen.getByRole('button', { name: /continue/i }));

    await waitFor(() =>
      expect(createDraft).toHaveBeenCalledWith({
        description: 'Need a driver in Indore, 18k a month.',
      }),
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

  it('says what a JD should include, before anything is written', () => {
    renderFirstRun();

    expect(screen.getByText(/for the best results, include/i)).toBeVisible();
    for (const point of [/salary, a month or a year/i, /must-have skills/i, /main duties/i]) {
      expect(screen.getByText(point)).toBeVisible();
    }
  });

  it('says what is missing when nothing is given', async () => {
    renderFirstRun();

    await userEvent.click(screen.getByRole('button', { name: /continue/i }));

    expect(await screen.findByText(/type a few lines about the role/i)).toBeInTheDocument();
    expect(createDraft).not.toHaveBeenCalled();
  });

  it('says why a file was refused, and stays', async () => {
    createDraft.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'UNSUPPORTED_FILE_TYPE',
        message: 'A job description must be a PDF or a Word (.docx) document.',
        fieldErrors: [{ field: 'file', message: 'must be a PDF or a .docx document' }],
      }),
    );
    renderFirstRun();
    const user = userEvent.setup();

    await user.upload(
      screen.getByLabelText(/job description document/i),
      new File(['%PDF-1.7'], 'jd.pdf', { type: 'application/pdf' }),
    );
    await user.click(screen.getByRole('button', { name: /continue/i }));

    expect(await screen.findByText('must be a PDF or a .docx document')).toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
  });
});
