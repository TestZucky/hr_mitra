import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { JobRequirements, Requirement } from '@/types';
import { RequirementsCard } from './RequirementsCard';

/**
 * The screen a screening decision can be traced back to.
 *
 * What is worth protecting here is what the card *says*, because each state
 * means something different to the person reading it: an empty list nobody has
 * read yet, one nobody could read, and one that genuinely asks for nothing are
 * three answers, not one. After that, that required and preferred stay apart,
 * and that a list which cannot be screened against is not sent.
 */

const { fetchRequirements, saveRequirements } = vi.hoisted(() => ({
  fetchRequirements: vi.fn(),
  saveRequirements: vi.fn(),
}));
vi.mock('../api', () => ({ fetchRequirements, saveRequirements }));

const PYTHON: Requirement = {
  kind: 'SKILL',
  label: 'Python',
  necessity: 'REQUIRED',
  alternatives: [],
  minimumYears: null,
};

const FRAMEWORK: Requirement = {
  kind: 'SKILL',
  label: 'FastAPI, Flask or Django',
  necessity: 'REQUIRED',
  alternatives: ['FastAPI', 'Flask', 'Django'],
  minimumYears: null,
};

const AWS: Requirement = { ...PYTHON, label: 'AWS', necessity: 'PREFERRED' };

const FIVE_YEARS: Requirement = {
  kind: 'EXPERIENCE',
  label: 'Building HTTP APIs in Python',
  necessity: 'REQUIRED',
  alternatives: [],
  minimumYears: 5,
};

function answering(answer: JobRequirements) {
  fetchRequirements.mockResolvedValue(answer);
}

function showCard(jobStatus: 'OPEN' | 'CLOSED' = 'OPEN') {
  return render(<RequirementsCard jobId="job-1" jobStatus={jobStatus} />);
}

afterEach(() => {
  fetchRequirements.mockReset();
  saveRequirements.mockReset();
});

describe('RequirementsCard', () => {
  it('says the description is still being read', async () => {
    answering({ status: 'PENDING', requirements: [] });

    showCard();

    expect(await screen.findByText(/reading the job description/i)).toBeInTheDocument();
  });

  it('says so when nobody could read the description', async () => {
    answering({ status: 'FAILED', requirements: [] });

    showCard();

    expect(await screen.findByText(/could not read the requirements/i)).toBeInTheDocument();
    // And what to do about it, which is the half a bare failure leaves out.
    expect(screen.getByText(/write them yourself/i)).toBeInTheDocument();
  });

  it('tells an opening that asks for nothing apart from one nobody has read', async () => {
    answering({ status: 'READY', requirements: [] });

    showCard();

    expect(await screen.findByText(/does not ask for anything in particular/i)).toBeInTheDocument();
    expect(screen.queryByText(/reading the job description/i)).not.toBeInTheDocument();
  });

  it('keeps required and preferred apart, and spells out the alternatives', async () => {
    answering({ status: 'READY', requirements: [PYTHON, FRAMEWORK, AWS] });

    showCard();

    const required = (await screen.findByRole('heading', { name: 'Required' })).closest('section');
    const preferred = screen.getByRole('heading', { name: 'Preferred' }).closest('section');
    expect(required).toHaveTextContent('Python');
    expect(required).toHaveTextContent('FastAPI, Flask or Django');
    expect(required).not.toHaveTextContent('AWS');
    expect(preferred).toHaveTextContent('AWS');
    // The one the shape exists for: three ways to meet one requirement.
    expect(required).toHaveTextContent('Any one of: FastAPI, Flask, Django');
  });

  it('shows the years a requirement asks for, which decide the screening', async () => {
    // They were stored, used by T17 and shown nowhere — the only way to find
    // out an opening wanted five years was to press Edit.
    answering({ status: 'READY', requirements: [FIVE_YEARS] });

    showCard();

    expect(await screen.findByText('Building HTTP APIs in Python')).toBeInTheDocument();
    expect(screen.getByText('5+ yrs')).toBeInTheDocument();
  });

  it('counts each group, so a list of twenty says how many must be met', async () => {
    answering({ status: 'READY', requirements: [PYTHON, FRAMEWORK, AWS] });

    showCard();

    const required = (await screen.findByRole('heading', { name: 'Required' })).closest('section');
    const preferred = screen.getByRole('heading', { name: 'Preferred' }).closest('section');
    expect(required).toHaveTextContent('2');
    expect(preferred).toHaveTextContent('1');
  });

  it('saves what the HR wrote, as the whole list', async () => {
    answering({ status: 'FAILED', requirements: [] });
    saveRequirements.mockResolvedValue({ status: 'READY', requirements: [PYTHON] });

    showCard();
    await userEvent.click(await screen.findByRole('button', { name: /write them/i }));
    await userEvent.click(screen.getByRole('button', { name: /add requirement/i }));
    await userEvent.type(screen.getByLabelText('Requirement 1'), 'Python');
    await userEvent.click(screen.getByRole('button', { name: /save requirements/i }));

    await waitFor(() => expect(saveRequirements).toHaveBeenCalledWith('job-1', [PYTHON]));
    // Back to reading it, showing what the server answered.
    expect(await screen.findByRole('heading', { name: 'Required' })).toBeInTheDocument();
  });

  it('turns years and alternatives into what the API stores', async () => {
    answering({ status: 'READY', requirements: [] });
    saveRequirements.mockResolvedValue({ status: 'READY', requirements: [] });

    showCard();
    await userEvent.click(await screen.findByRole('button', { name: /write them/i }));
    await userEvent.click(screen.getByRole('button', { name: /add requirement/i }));
    await userEvent.selectOptions(screen.getByLabelText('Kind of requirement 1'), 'EXPERIENCE');
    await userEvent.type(screen.getByLabelText('Requirement 1'), '4+ years');
    await userEvent.type(screen.getByLabelText('Minimum years for requirement 1'), '4');
    await userEvent.type(
      screen.getByLabelText('Alternatives for requirement 1'),
      'FastAPI, Flask , ',
    );
    await userEvent.click(screen.getByRole('button', { name: /save requirements/i }));

    await waitFor(() =>
      expect(saveRequirements).toHaveBeenCalledWith('job-1', [
        {
          kind: 'EXPERIENCE',
          label: '4+ years',
          necessity: 'REQUIRED',
          // Trimmed, and the trailing comma is not a third alternative.
          alternatives: ['FastAPI', 'Flask'],
          minimumYears: 4,
        },
      ]),
    );
  });

  it('does not send a requirement with nothing written on it', async () => {
    answering({ status: 'READY', requirements: [] });

    showCard();
    await userEvent.click(await screen.findByRole('button', { name: /write them/i }));
    await userEvent.click(screen.getByRole('button', { name: /add requirement/i }));
    await userEvent.click(screen.getByRole('button', { name: /save requirements/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/give this requirement a name/i);
    expect(saveRequirements).not.toHaveBeenCalled();
  });

  it('puts a refusal from the server on the row it belongs to', async () => {
    answering({ status: 'READY', requirements: [PYTHON] });
    saveRequirements.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Request validation failed',
        fieldErrors: [{ field: 'requirements.0.label', message: 'must be at most 100 characters' }],
      }),
    );

    showCard();
    await userEvent.click(await screen.findByRole('button', { name: /edit/i }));
    await userEvent.click(screen.getByRole('button', { name: /save requirements/i }));

    const alerts = await screen.findAllByRole('alert');
    expect(alerts.map((alert) => alert.textContent).join(' ')).toContain(
      'must be at most 100 characters',
    );
    // Still in the editor, with what was typed still there to fix.
    expect(screen.getByLabelText('Requirement 1')).toHaveValue('Python');
  });

  it('says why a save was refused when the refusal is about the job', async () => {
    answering({ status: 'READY', requirements: [PYTHON] });
    saveRequirements.mockRejectedValue(
      new ApiError({ status: 409, code: 'JOB_CLOSED', message: 'This job is closed.' }),
    );

    showCard();
    await userEvent.click(await screen.findByRole('button', { name: /edit/i }));
    await userEvent.click(screen.getByRole('button', { name: /save requirements/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent('This job is closed.');
  });

  it('offers no editing on a closed opening', async () => {
    answering({ status: 'READY', requirements: [PYTHON] });

    showCard('CLOSED');

    expect(await screen.findByRole('heading', { name: 'Required' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /edit/i })).not.toBeInTheDocument();
  });

  it('offers to try again when the list could not be loaded', async () => {
    fetchRequirements.mockRejectedValue(
      new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' }),
    );

    showCard();
    expect(await screen.findByText('Something went wrong.')).toBeInTheDocument();

    fetchRequirements.mockResolvedValue({ status: 'READY', requirements: [PYTHON] });
    await userEvent.click(screen.getByRole('button', { name: /try again/i }));

    expect(await screen.findByRole('heading', { name: 'Required' })).toBeInTheDocument();
  });
});
