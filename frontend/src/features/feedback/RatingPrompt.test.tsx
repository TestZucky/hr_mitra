import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { markTutorialSeen } from '@/features/tutorial/tutorialStorage';
import { stubLocalStorage } from '@/test/memoryStorage';
import { mayHaveReachedMilestone } from './milestones';
import { RatingPrompt } from './RatingPrompt';

/**
 * The faces at a milestone. Worth protecting: it appears only when the API
 * says one is due, asks again after an upload, and "not now" is sent as an
 * answer so it does not come back.
 */

const { fetchRatingPrompt, sendRating } = vi.hoisted(() => ({
  fetchRatingPrompt: vi.fn(),
  sendRating: vi.fn(),
}));
vi.mock('./api', () => ({ fetchRatingPrompt, sendRating }));

// The prompt waits for the first-run tour on a new device; these start after it.
beforeEach(() => {
  stubLocalStorage();
  markTutorialSeen();
});

afterEach(() => {
  fetchRatingPrompt.mockReset();
  sendRating.mockReset();
});

describe('RatingPrompt', () => {
  it('shows nothing until a milestone is due, and asks again after an upload', async () => {
    fetchRatingPrompt.mockResolvedValueOnce(null).mockResolvedValueOnce(1);
    render(<RatingPrompt />);

    await vi.waitFor(() => expect(fetchRatingPrompt).toHaveBeenCalledTimes(1));
    expect(screen.queryByRole('region', { name: 'Rate HR Mitra' })).toBeNull();

    mayHaveReachedMilestone();

    expect(await screen.findByRole('button', { name: 'Very happy' })).toBeVisible();
  });

  it('sends a face with the milestone it was asked at', async () => {
    fetchRatingPrompt.mockResolvedValue(25);
    sendRating.mockResolvedValue(undefined);
    render(<RatingPrompt />);

    await userEvent.click(await screen.findByRole('button', { name: 'Happy' }));

    expect(sendRating).toHaveBeenCalledWith(25, 4);
    expect(await screen.findByText('Thanks, that helps.')).toBeVisible();
  });

  it('does not ask on top of the first-run tour', async () => {
    localStorage.clear();
    fetchRatingPrompt.mockResolvedValue(1);
    render(<RatingPrompt />);

    await Promise.resolve();
    expect(fetchRatingPrompt).not.toHaveBeenCalled();
  });

  it('counts closing it as an answer', async () => {
    fetchRatingPrompt.mockResolvedValue(1);
    sendRating.mockResolvedValue(undefined);
    render(<RatingPrompt />);

    await userEvent.click(await screen.findByRole('button', { name: 'Not now' }));

    expect(sendRating).toHaveBeenCalledWith(1, null);
    expect(screen.queryByRole('region', { name: 'Rate HR Mitra' })).toBeNull();
  });
});
