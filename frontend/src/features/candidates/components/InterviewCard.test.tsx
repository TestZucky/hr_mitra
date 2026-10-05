import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { Allowance, ApplicationStatus, Interview } from '@/types';
import { useInterview } from '../useInterview';
import { InterviewCard } from './InterviewCard';

/** The page holds the state and hands it down; this is that, alone. */
function Card({
  applicationId,
  applicationStatus = 'TELEPHONIC_ROUND',
  allowance = null,
  canSend = false,
  onSent,
}: {
  applicationId: string;
  applicationStatus?: ApplicationStatus;
  allowance?: Allowance | null;
  canSend?: boolean;
  onSent?: () => void;
}) {
  return (
    <InterviewCard
      applicationId={applicationId}
      applicationStatus={applicationStatus}
      state={useInterview(applicationId)}
      allowance={allowance}
      canSend={canSend}
      onSent={onSent}
    />
  );
}

/**
 * The telephonic round on the candidate page (D21): where the link is, a way
 * to send a new one, and once scored, the result with every answer.
 */

const { fetchInterview, resendInterview } = vi.hoisted(() => ({
  fetchInterview: vi.fn(),
  resendInterview: vi.fn(),
}));
vi.mock('../api', () => ({
  fetchInterview,
  resendInterview,
  interviewRecordingUrl: (id: string) => `/applications/${id}/interview/recording`,
  interviewPhotoUrl: (id: string, index: number) => `/applications/${id}/interview/photos/${index}`,
}));

function interview(overrides: Partial<Interview> = {}): Interview {
  return {
    id: 'int-1',
    status: 'INVITED',
    awaitingResult: true,
    createdAt: '2026-09-26T10:00:00Z',
    emailSentAt: '2026-09-26T10:00:00Z',
    expiresAt: '2026-10-06T10:00:00Z',
    attempts: 0,
    completedAt: null,
    hasRecording: false,
    photoCount: 0,
    offTopicCount: 0,
    endedOffTopic: false,
    questions: ['What do you do?'],
    answers: null,
    summary: null,
    notes: null,
    narrative: null,
    highlights: null,
    followUps: null,
    result: null,
    score: null,
    ...overrides,
  };
}

beforeEach(() => {
  fetchInterview.mockReset();
  resendInterview.mockReset();
});

describe('InterviewCard', () => {
  it('says the link went out, and sends a new one when asked', async () => {
    fetchInterview.mockResolvedValue(interview({ attempts: 1 }));
    resendInterview.mockResolvedValue(interview({ emailSentAt: '2026-09-27T10:00:00Z' }));
    render(<Card applicationId="app-1" />);

    expect(await screen.findByText(/Link emailed/)).toBeVisible();
    expect(screen.getByText(/Started 1 time/)).toBeVisible();

    await userEvent.click(screen.getByRole('button', { name: /resend link/i }));
    expect(resendInterview).toHaveBeenCalledWith('app-1');
  });

  it('past the hourly resend limit, says how long to wait and holds the button', async () => {
    fetchInterview.mockResolvedValue(interview());
    resendInterview.mockRejectedValue(
      new ApiError({
        status: 429,
        code: 'TOO_MANY_REQUESTS',
        message: 'Too many requests. Try again shortly.',
        retryAfterSeconds: 1380,
      }),
    );
    render(<Card applicationId="app-1" />);

    await userEvent.click(await screen.findByRole('button', { name: /resend link/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'You have sent a lot of links in the last hour. You can send another in 23 minutes.',
    );
    expect(screen.getByRole('button', { name: /resend link/i })).toBeDisabled();
  });

  it('shows the result, the summary, and every answer with its mark', async () => {
    fetchInterview.mockResolvedValue(
      interview({
        status: 'COMPLETED',
        completedAt: '2026-09-27T10:00:00Z',
        hasRecording: true,
        result: 'PASS',
        summary: 'Three years of B2B writing; thirty days notice.',
        answers: [
          {
            question: 'What do you do?',
            answer: 'I write buyer guides for finance teams.',
            startMs: 3000,
            endMs: 8000,
            answered: true,
            score: 8,
            reason: 'Specific and relevant.',
            quote: 'buyer guides',
          },
        ],
      }),
    );
    render(<Card applicationId="app-1" applicationStatus="SHORTLISTED" />);

    expect(await screen.findByText('Passed, shortlisted')).toBeVisible();
    expect(screen.getByText(/thirty days notice/)).toBeVisible();
    expect(screen.getByText('I write buyer guides for finance teams.')).toBeVisible();
    expect(screen.getByText('8/10')).toBeVisible();
    expect(screen.getByRole('button', { name: /play answer/i })).toBeVisible();
    expect(screen.queryByText(/Completed on attempt/)).toBeNull();
  });

  it('says which attempt a scored interview was completed on, after a restart', async () => {
    fetchInterview.mockResolvedValue(
      interview({
        status: 'COMPLETED',
        completedAt: '2026-09-27T10:00:00Z',
        attempts: 3,
        result: 'PASS',
      }),
    );
    render(<Card applicationId="app-1" />);

    expect(await screen.findByText('Completed on attempt 3')).toBeVisible();
  });

  it('tells the HR the candidate kept going off topic, and that the call was ended', async () => {
    fetchInterview.mockResolvedValue(
      interview({
        status: 'COMPLETED',
        completedAt: '2026-09-27T10:00:00Z',
        result: 'PASS',
        offTopicCount: 4,
        endedOffTopic: true,
      }),
    );
    render(<Card applicationId="app-1" />);

    expect(await screen.findByText('Went off topic 4 times, call ended')).toBeVisible();
  });

  it('shows each answer out of its points and the call out of 100', async () => {
    fetchInterview.mockResolvedValue(
      interview({
        status: 'COMPLETED',
        completedAt: '2026-09-27T10:00:00Z',
        result: 'PASS',
        answers: [
          {
            question: 'Tell me about your recent project.',
            answer: 'I built the payouts API.',
            startMs: null,
            endMs: null,
            answered: true,
            score: 8,
            reason: 'Specific.',
            quote: 'payouts API',
            weight: 20,
            points: 16,
          },
          {
            question: 'What is your notice period?',
            answer: 'Thirty days.',
            startMs: null,
            endMs: null,
            answered: true,
            score: 9,
            reason: 'Clear.',
            quote: 'Thirty days',
            weight: 0,
            points: 0,
          },
        ],
      }),
    );
    render(<Card applicationId="app-1" />);

    expect(await screen.findByLabelText('Score 16 out of 100')).toBeVisible();
    expect(screen.getByText('16/20')).toBeVisible();
    // Worth nothing: a flag, not a mark.
    expect(screen.getByText('Noted')).toBeVisible();
  });

  it('shows the photos from the call, or says there are none', async () => {
    fetchInterview.mockResolvedValue(
      interview({
        status: 'COMPLETED',
        completedAt: '2026-09-27T10:00:00Z',
        result: 'UNSURE',
        photoCount: 3,
      }),
    );
    const { unmount } = render(<Card applicationId="app-1" />);

    const photos = await screen.findAllByRole('img', { name: /from the call/ });
    expect(photos).toHaveLength(3);
    expect(photos[2]).toHaveAttribute('src', '/applications/app-1/interview/photos/2');
    unmount();

    fetchInterview.mockResolvedValue(
      interview({
        status: 'COMPLETED',
        completedAt: '2026-09-27T10:00:00Z',
        result: 'UNSURE',
        photoCount: 0,
      }),
    );
    render(<Card applicationId="app-1" />);
    expect(await screen.findByText(/No photos from this call/)).toBeVisible();
  });

  it('says no link was sent, and why one might not be', async () => {
    fetchInterview.mockResolvedValue(null);
    render(<Card applicationId="app-1" />);

    const note = await screen.findByText(/No AI interview link has been sent/);
    expect(note).toBeVisible();
    // Past the free plan's calls there is never going to be one, so the HR is
    // told what to do instead of waiting.
    expect(note).toHaveTextContent(/free AI phone screens/);
    expect(note).toHaveTextContent(/call the candidate yourself/);
  });

  it('says the free AI phone screens are why, once they are used up', async () => {
    fetchInterview.mockResolvedValue(null);
    render(
      <MemoryRouter>
        <Card applicationId="app-1" allowance={{ used: 5, allowance: 5 }} />
      </MemoryRouter>,
    );

    const note = await screen.findByText(/No AI interview link was sent/);
    expect(note).toHaveTextContent(/used all 5 free AI phone screens/);
    expect(screen.getByRole('link', { name: /paid plan/i })).toHaveAttribute(
      'href',
      '/contact?topic=BILLING',
    );
  });

  it('sends a first link to a candidate who got none, once there are calls left', async () => {
    fetchInterview.mockResolvedValue(null);
    resendInterview.mockResolvedValue(interview());
    const onSent = vi.fn();
    render(
      <Card applicationId="app-1" allowance={{ used: 3, allowance: 5 }} canSend onSent={onSent} />,
    );

    await userEvent.click(await screen.findByRole('button', { name: 'Send AI interview link' }));

    expect(resendInterview).toHaveBeenCalledWith('app-1');
    expect(await screen.findByText(/Link emailed/)).toBeVisible();
    // It spent one, so the page asks the free plan again.
    expect(onSent).toHaveBeenCalled();
  });

  it('offers no send button when the calls are used up', async () => {
    fetchInterview.mockResolvedValue(null);
    render(
      <MemoryRouter>
        <Card applicationId="app-1" allowance={{ used: 5, allowance: 5 }} canSend />
      </MemoryRouter>,
    );

    await screen.findByText(/No AI interview link was sent/);
    expect(screen.queryByRole('button', { name: /send/i })).not.toBeInTheDocument();
  });

  it('offers no send button for a candidate it cannot reach', async () => {
    fetchInterview.mockResolvedValue(null);
    render(<Card applicationId="app-1" allowance={{ used: 0, allowance: 5 }} />);

    await screen.findByText(/No AI interview link has been sent/);
    expect(screen.queryByRole('button', { name: /send/i })).not.toBeInTheDocument();
  });
});
