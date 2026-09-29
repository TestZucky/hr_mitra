import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { ApplicationDetail, Allowance, ScreeningDecision, ScreeningRun } from '@/types';
import { DecisionPanel } from './DecisionPanel';

/**
 * The next step for a candidate (D23), and the conflict check behind it.
 *
 * The thing worth protecting is what happens when **the copy on screen is out
 * of date**, another tab decided, or a screening landed while the page sat
 * open. The decision has to carry the `updatedAt` it was made from, the
 * refusal has to be shown as the server wrote it, and the page has to be
 * reloaded underneath it: being told you were out of date is only useful if
 * you are then shown what is true.
 */

const { decide } = vi.hoisted(() => ({ decide: vi.fn() }));
vi.mock('../api', () => ({ decide }));

function run(decision: ScreeningDecision): ScreeningRun {
  return {
    id: 'run-1',
    decision,
    matchedRequirements: [],
    missingRequirements: [],
    uncertainRequirements: [],
    reason: 'because',
    matchPercent: 57,
    modelName: 'gpt-5.4-mini',
    promptVersion: 'v3',
    createdAt: '2026-09-22T09:00:00Z',
  };
}

function application(overrides: Partial<ApplicationDetail> = {}): ApplicationDetail {
  return {
    id: 'app-1',
    job: { id: 'job-1', title: 'Senior Backend Engineer' },
    cvFileName: 'priya-sharma-cv.pdf',
    status: 'SCREENED',
    failureReason: null,
    overriddenAt: null,
    updatedAt: '2026-09-22T10:00:00Z',
    candidateName: 'Priya Sharma',
    candidateEmail: 'priya@example.test',
    candidatePhoneNumber: '+919820000000',
    candidate: {
      currentRole: null,
      location: null,
      totalExperienceYears: null,
      skills: [],
    },
    // In the grey area: the one AI verdict a person decides about.
    screening: run('REVIEW'),
    history: [],
    prescreenQuestions: null,
    ...overrides,
  };
}

function renderPanel(overrides: Partial<ApplicationDetail> = {}) {
  const onDecided = vi.fn();
  const onStale = vi.fn();
  render(
    <DecisionPanel application={application(overrides)} onDecided={onDecided} onStale={onStale} />,
  );
  return { onDecided, onStale };
}

function renderWithAllowance(interviewAllowance: Allowance) {
  render(
    <MemoryRouter>
      <DecisionPanel
        application={application()}
        onDecided={vi.fn()}
        onStale={vi.fn()}
        interviewAllowance={interviewAllowance}
      />
    </MemoryRouter>,
  );
}

afterEach(() => decide.mockReset());

describe('DecisionPanel', () => {
  it('sends the decision with the copy it was made from', async () => {
    const decided = application({ status: 'TELEPHONIC_ROUND', updatedAt: '2026-09-22T11:00:00Z' });
    decide.mockResolvedValue(decided);
    const { onDecided } = renderPanel();

    await userEvent.click(screen.getByRole('button', { name: /move to telephonic round/i }));

    // The token, not just the verdict: without it the second of two tabs
    // overwrites the first with nothing to show it happened.
    expect(decide).toHaveBeenCalledWith('app-1', 'TELEPHONIC_ROUND', '2026-09-22T10:00:00Z');
    // The server sends the whole application back, so the page needs no second
    // request, and no moment showing the verdict that was just replaced.
    await vi.waitFor(() => expect(onDecided).toHaveBeenCalledWith(decided));
  });

  it('waits for the AI interview result before offering the step out of the round', () => {
    render(
      <DecisionPanel
        application={application({ status: 'TELEPHONIC_ROUND', screening: run('PASS') })}
        onDecided={vi.fn()}
        onStale={vi.fn()}
        awaitingInterview
      />,
    );

    expect(screen.getByText('Waiting for the AI interview result')).toBeVisible();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('asks before a decision cancels an unused interview link', async () => {
    decide.mockResolvedValue(application({ status: 'REJECTED' }));
    render(
      <DecisionPanel
        application={application({ status: 'TELEPHONIC_ROUND', screening: run('PASS') })}
        onDecided={vi.fn()}
        onStale={vi.fn()}
        unusedLink
      />,
    );

    await userEvent.click(screen.getByRole('button', { name: /^reject$/i }));

    expect(await screen.findByText('Cancel the AI interview link?')).toBeVisible();
    expect(decide).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Reject anyway' }));
    expect(decide).toHaveBeenCalledWith('app-1', 'REJECTED', '2026-09-22T10:00:00Z');
  });

  it('counts the free AI phone screens beside the move into the round', () => {
    renderWithAllowance({ used: 3, allowance: 5 });

    expect(screen.getByText('2 of 5 free AI phone screens left')).toBeVisible();
  });

  it('asks before a move that will get no AI call, and moves only once confirmed', async () => {
    decide.mockResolvedValue(application({ status: 'TELEPHONIC_ROUND' }));
    renderWithAllowance({ used: 5, allowance: 5 });

    await userEvent.click(screen.getByRole('button', { name: /move to telephonic round/i }));

    // Told before the click lands, not left to find out there is no link.
    expect(screen.getByText(/no AI call link will be sent/i)).toBeVisible();
    expect(screen.getByRole('link', { name: /paid plan/i })).toHaveAttribute(
      'href',
      '/contact?topic=BILLING',
    );
    expect(decide).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: /move without an ai call/i }));

    expect(decide).toHaveBeenCalledWith('app-1', 'TELEPHONIC_ROUND', '2026-09-22T10:00:00Z');
  });

  it('offers shortlisting only from the telephonic round', () => {
    renderPanel({ status: 'TELEPHONIC_ROUND', screening: run('PASS') });

    expect(screen.getByRole('button', { name: /^shortlist/i })).toBeVisible();
    expect(screen.getByRole('button', { name: /^reject/i })).toBeVisible();
    expect(screen.queryByRole('button', { name: /telephonic/i })).not.toBeInTheDocument();
  });

  it.each([
    // Moved on by itself: nobody needs to decide what the bar already has.
    ['a PASS', { screening: run('PASS') }],
    ['the last step', { status: 'SHORTLISTED' as const }],
    // The HR's own rejection, or one with no failed AI interview behind it.
    ['a rejection', { status: 'REJECTED' as const }],
  ])('offers nothing for %s', (_, overrides) => {
    const { container } = render(
      <DecisionPanel application={application(overrides)} onDecided={vi.fn()} onStale={vi.fn()} />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it.each([
    [
      'a CV the AI analysis rejected',
      { screening: run('REJECT') },
      false,
      /move to telephonic round anyway/i,
      'TELEPHONIC_ROUND',
    ],
    [
      'a candidate the AI interview rejected',
      { status: 'REJECTED' as const, screening: run('PASS') },
      true,
      /shortlist anyway/i,
      'SHORTLISTED',
    ],
  ])(
    'lets the HR overrule %s, once confirmed, and nothing else',
    async (_, overrides, interviewFailed, label, verdict) => {
      decide.mockResolvedValue(application());
      render(
        <DecisionPanel
          application={application(overrides)}
          onDecided={vi.fn()}
          onStale={vi.fn()}
          interviewFailed={interviewFailed}
        />,
      );

      expect(screen.getAllByRole('button')).toHaveLength(1);
      await userEvent.click(screen.getByRole('button', { name: label }));
      expect(decide).not.toHaveBeenCalled();
      expect(screen.getByText('Overrule the AI?')).toBeVisible();

      await userEvent.click(screen.getAllByRole('button', { name: label }).at(-1)!);

      expect(decide).toHaveBeenCalledWith('app-1', verdict, '2026-09-22T10:00:00Z');
    },
  );

  it('shows the refusal and reloads when somebody else got there first', async () => {
    decide.mockRejectedValue(
      new ApiError({
        status: 409,
        code: 'STALE_APPLICATION',
        message:
          'Someone else already updated this candidate. Reload to see where they are now, and decide again.',
      }),
    );
    const { onDecided, onStale } = renderPanel();

    await userEvent.click(screen.getByRole('button', { name: /^reject/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Someone else already updated this candidate.',
    );
    // Reloaded underneath the warning: a message telling somebody to reload,
    // on a page that does not, is a dead end.
    expect(onStale).toHaveBeenCalled();
    expect(onDecided).not.toHaveBeenCalled();
  });

  it('does not reload for a refusal that reloading would not fix', async () => {
    decide.mockRejectedValue(
      new ApiError({ status: 0, code: 'NETWORK_FAILURE', message: 'Could not reach the server.' }),
    );
    const { onStale } = renderPanel();

    await userEvent.click(screen.getByRole('button', { name: /move to telephonic round/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach the server.');
    expect(onStale).not.toHaveBeenCalled();
    // Still usable: the decision was never made, so the HR can try again.
    expect(screen.getByRole('button', { name: /move to telephonic round/i })).toBeEnabled();
  });

  it('will not let a second click race the first', async () => {
    decide.mockReturnValue(new Promise(() => {}));
    renderPanel();

    await userEvent.click(screen.getByRole('button', { name: /move to telephonic round/i }));

    // The token the first click sent is stale the moment it lands, so a second
    // decision made from the same copy would refuse itself.
    expect(screen.getByRole('button', { name: /^reject/i })).toBeDisabled();
    expect(decide).toHaveBeenCalledTimes(1);
  });
});
