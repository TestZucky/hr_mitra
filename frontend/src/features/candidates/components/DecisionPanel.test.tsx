import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { ApplicationDetail } from '@/types';
import { DecisionPanel } from './DecisionPanel';

/**
 * The two decisions, and the conflict check that is the point of them.
 *
 * The thing worth protecting is what happens when **the copy on screen is out
 * of date** — another tab decided, or a screening landed while the page sat
 * open. The decision has to carry the `updatedAt` it was made from, the
 * refusal has to be shown as the server wrote it, and the page has to be
 * reloaded underneath it: being told you were out of date is only useful if
 * you are then shown what is true.
 */

const { decide } = vi.hoisted(() => ({ decide: vi.fn() }));
vi.mock('../api', () => ({ decide }));

function application(overrides: Partial<ApplicationDetail> = {}): ApplicationDetail {
  return {
    id: 'app-1',
    job: { id: 'job-1', title: 'Senior Backend Engineer' },
    cvFileName: 'priya-sharma-cv.pdf',
    status: 'SCREENED',
    failureReason: null,
    updatedAt: '2026-09-22T10:00:00Z',
    candidateName: 'Priya Sharma',
    candidateEmail: 'priya@example.test',
    candidatePhoneNumber: '+919820000000',
    candidate: {
      currentRole: null,
      location: null,
      totalExperienceYears: null,
      skills: [],
      projects: [],
      achievements: [],
    },
    screening: null,
    history: [],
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

afterEach(() => decide.mockReset());

describe('DecisionPanel', () => {
  it('sends the decision with the copy it was made from', async () => {
    const decided = application({ status: 'SHORTLISTED', updatedAt: '2026-09-22T11:00:00Z' });
    decide.mockResolvedValue(decided);
    const { onDecided } = renderPanel();

    await userEvent.click(screen.getByRole('button', { name: /move to interview/i }));

    // The token, not just the verdict: without it the second of two tabs
    // overwrites the first with nothing to show it happened.
    expect(decide).toHaveBeenCalledWith('app-1', 'SHORTLISTED', '2026-09-22T10:00:00Z');
    // The server sends the whole application back, so the page needs no second
    // request — and no moment showing the verdict that was just replaced.
    await vi.waitFor(() => expect(onDecided).toHaveBeenCalledWith(decided));
  });

  it('offers two decisions and no third, and says which one stands', () => {
    renderPanel({ status: 'REJECTED' });

    expect(screen.getByText('Rejected. You can change this.')).toBeVisible();
    expect(screen.getByRole('button', { name: /reject/i })).toHaveAttribute('aria-pressed', 'true');
    // REVIEW is the engine's honest answer to a thin CV, not a decision a
    // person can make (T17).
    expect(screen.queryByRole('button', { name: /review/i })).not.toBeInTheDocument();
  });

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

    await userEvent.click(screen.getByRole('button', { name: /move to interview/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach the server.');
    expect(onStale).not.toHaveBeenCalled();
    // Still usable: the decision was never made, so the HR can try again.
    expect(screen.getByRole('button', { name: /move to interview/i })).toBeEnabled();
  });

  it('will not let a second click race the first', async () => {
    decide.mockReturnValue(new Promise(() => {}));
    renderPanel();

    await userEvent.click(screen.getByRole('button', { name: /move to interview/i }));

    // The token the first click sent is stale the moment it lands, so a second
    // decision made from the same copy would refuse itself.
    expect(screen.getByRole('button', { name: /^reject/i })).toBeDisabled();
    expect(decide).toHaveBeenCalledTimes(1);
  });
});
