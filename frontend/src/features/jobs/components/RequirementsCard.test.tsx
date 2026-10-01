import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { JobRequirements, Requirement } from '@/types';
import { EMPTY_PROFILE } from '../roleProfile';
import { RequirementsCard } from './RequirementsCard';

/**
 * The screen a screening decision can be traced back to.
 *
 * What is worth protecting here is what the card *says*, because each state
 * means something different to the person reading it: an empty list nobody has
 * read yet, one nobody could read, and one that genuinely asks for nothing are
 * three answers, not one. After that, that must-have and good-to-have stay apart,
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

function answering(answer: Omit<JobRequirements, 'profile'> & Partial<JobRequirements>) {
  fetchRequirements.mockResolvedValue({ profile: null, ...answer });
}

function showCard(jobStatus: 'DRAFT' | 'OPEN' | 'CLOSED' = 'DRAFT') {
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

  it('is fixed once published, and says why', async () => {
    answering({ status: 'READY', requirements: [PYTHON] });

    showCard('OPEN');

    expect(await screen.findByText(/This opening is published, so they are fixed/)).toBeVisible();
    expect(screen.queryByRole('button', { name: /edit/i })).not.toBeInTheDocument();
  });

  it('shows the role profile and saves it corrected with the requirements', async () => {
    answering({
      status: 'READY',
      requirements: [PYTHON],
      profile: { ...EMPTY_PROFILE, seniority: 'SENIOR', responsibilities: ['Build REST APIs'] },
    });
    saveRequirements.mockImplementation((_id, requirements, profile) =>
      Promise.resolve({ status: 'READY', requirements, profile }),
    );
    showCard();

    expect(await screen.findByText(/Senior/)).toBeVisible();
    expect(screen.getByText('Build REST APIs')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: /edit/i }));
    const domain = screen.getByPlaceholderText('e.g. FinTech');
    await userEvent.type(domain, 'Payments');
    await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

    await waitFor(() =>
      expect(saveRequirements).toHaveBeenCalledWith(
        'job-1',
        [PYTHON],
        expect.objectContaining({ domain: 'Payments', seniority: 'SENIOR' }),
      ),
    );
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

  it('keeps must-have and good-to-have apart', async () => {
    answering({ status: 'READY', requirements: [PYTHON, FRAMEWORK, AWS] });

    showCard();

    const mustHave = (await screen.findByRole('heading', { name: 'Must have' })).closest('section');
    const goodToHave = screen.getByRole('heading', { name: 'Good to have' }).closest('section');
    expect(mustHave).toHaveTextContent('Python');
    expect(mustHave).toHaveTextContent('FastAPI, Flask or Django');
    expect(mustHave).not.toHaveTextContent('AWS');
    expect(goodToHave).toHaveTextContent('AWS');
    // Sections with nothing in them are left out, not shown empty.
    expect(screen.queryByRole('heading', { name: 'Location' })).not.toBeInTheDocument();
  });

  it('shows the years a requirement asks for, which decide the screening', async () => {
    // They were stored, used by T17 and shown nowhere, the only way to find
    // out an opening wanted five years was to press Edit.
    answering({ status: 'READY', requirements: [FIVE_YEARS] });

    showCard();

    const experience = (await screen.findByRole('heading', { name: 'Experience' })).closest(
      'section',
    );
    expect(experience).toHaveTextContent('Building HTTP APIs in Python (5+ years)');
  });

  it('saves what the HR wrote, as the whole list', async () => {
    answering({ status: 'FAILED', requirements: [] });
    saveRequirements.mockResolvedValue({ status: 'READY', requirements: [PYTHON] });

    showCard();
    await userEvent.click(await screen.findByRole('button', { name: /write them/i }));
    await userEvent.click(screen.getByRole('button', { name: /add requirement/i }));
    await userEvent.type(screen.getByLabelText('Requirement 1'), 'Python');
    await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

    await waitFor(() =>
      expect(saveRequirements).toHaveBeenCalledWith('job-1', [PYTHON], EMPTY_PROFILE),
    );
    // Back to reading it, showing what the server answered.
    expect(await screen.findByRole('heading', { name: 'Must have' })).toBeInTheDocument();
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
    await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

    await waitFor(() =>
      expect(saveRequirements).toHaveBeenCalledWith(
        'job-1',
        [
          {
            kind: 'EXPERIENCE',
            label: '4+ years',
            necessity: 'REQUIRED',
            // Trimmed, and the trailing comma is not a third alternative.
            alternatives: ['FastAPI', 'Flask'],
            minimumYears: 4,
          },
        ],
        EMPTY_PROFILE,
      ),
    );
  });

  it('does not send a requirement with nothing written on it', async () => {
    answering({ status: 'READY', requirements: [] });

    showCard();
    await userEvent.click(await screen.findByRole('button', { name: /write them/i }));
    await userEvent.click(screen.getByRole('button', { name: /add requirement/i }));
    await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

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
    await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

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
    await userEvent.click(screen.getByRole('button', { name: /^save$/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent('This job is closed.');
  });

  it('offers no editing on a closed opening', async () => {
    answering({ status: 'READY', requirements: [PYTHON] });

    showCard('CLOSED');

    expect(await screen.findByRole('heading', { name: 'Must have' })).toBeInTheDocument();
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

    expect(await screen.findByRole('heading', { name: 'Must have' })).toBeInTheDocument();
  });
});
