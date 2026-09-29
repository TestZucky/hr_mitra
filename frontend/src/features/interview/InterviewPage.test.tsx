import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { PublicInterview } from '@/types';
import { InterviewPage } from './InterviewPage';

/**
 * The page a candidate's link opens (D21). Worth protecting: nothing starts
 * without consent, a link that no longer works says why, and a call that
 * cannot connect leaves the link usable rather than failing silently.
 */

const { fetchPublicInterview, startInterview, sendRecording } = vi.hoisted(() => ({
  fetchPublicInterview: vi.fn(),
  startInterview: vi.fn(),
  sendRecording: vi.fn(),
}));
vi.mock('./api', () => ({ fetchPublicInterview, startInterview, sendRecording }));

const INVITED: PublicInterview = {
  state: 'INVITED',
  firstName: 'Priya',
  jobTitle: 'Content Writer',
  company: 'Tijori Cloud',
  questionCount: 5,
  maxSeconds: 600,
};

function renderPage() {
  render(
    <MemoryRouter initialEntries={['/interview/a-token']}>
      <Routes>
        <Route path="/interview/:token" element={<InterviewPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  fetchPublicInterview.mockReset();
  startInterview.mockReset();
});

describe('InterviewPage', () => {
  it('says who the interview is for, and starts nothing until the candidate agrees', async () => {
    fetchPublicInterview.mockResolvedValue(INVITED);
    renderPage();

    expect(await screen.findByText(/Hi Priya/)).toBeVisible();
    // They confirm who they are, and are told about the camera photos.
    expect(screen.getByText(/I confirm I am/)).toHaveTextContent('Priya');
    expect(screen.getByText(/takes 3 photos/)).toBeVisible();
    expect(screen.getByText('Content Writer')).toBeVisible();
    expect(screen.getByText(/10 minutes/)).toBeVisible();
    const start = screen.getByRole('button', { name: /start interview/i });
    expect(start).toBeDisabled();

    await userEvent.click(screen.getByRole('checkbox'));
    expect(start).toBeEnabled();
  });

  it.each([
    ['COMPLETED', 'You have completed this interview'],
    ['EXPIRED', 'This link has expired'],
    ['CANCELLED', 'This link was replaced'],
    ['ROLE_FILLED', 'This role has been filled'],
    ['PAUSED', 'Hiring for this role is paused'],
    ['NO_LONGER_NEEDED', 'This interview is no longer needed'],
  ] as const)('says why a %s link starts nothing', async (state, title) => {
    fetchPublicInterview.mockResolvedValue({ ...INVITED, state });
    renderPage();

    expect(await screen.findByText(title)).toBeVisible();
    expect(screen.queryByRole('button', { name: /start interview/i })).not.toBeInTheDocument();
  });

  it('says so when the link was never valid', async () => {
    fetchPublicInterview.mockRejectedValue(
      new ApiError({
        status: 404,
        code: 'NOT_FOUND',
        message: 'This interview link is not valid.',
      }),
    );
    renderPage();

    expect(await screen.findByText('This link does not work')).toBeVisible();
    expect(screen.getByText('This interview link is not valid.')).toBeVisible();
  });

  it('keeps the link usable when the call cannot connect', async () => {
    fetchPublicInterview.mockResolvedValue(INVITED);
    startInterview.mockResolvedValue({
      clientSecret: 'ek_test',
      model: 'gpt-realtime-2.1-mini',
      questions: ['First?'],
      maxSeconds: 600,
    });
    renderPage();

    await userEvent.click(await screen.findByRole('checkbox'));
    await userEvent.click(screen.getByRole('button', { name: /start interview/i }));

    // jsdom has no microphone, which is exactly a call that cannot connect.
    expect(await screen.findByText('The call stopped')).toBeVisible();
    expect(screen.getByText(/could not be connected/)).toBeVisible();
    expect(screen.getByRole('button', { name: 'Start again' })).toBeVisible();
    expect(sendRecording).not.toHaveBeenCalled();
  });
});
