import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { InterviewPhotos } from './InterviewPhotos';

/** A click on a photo opens it large; arrows step through the rest. */

vi.mock('../api', () => ({
  interviewPhotoUrl: (id: string, index: number) => `/applications/${id}/interview/photos/${index}`,
}));

describe('InterviewPhotos', () => {
  it('opens a photo large on click and steps to the others', async () => {
    const user = userEvent.setup();
    render(<InterviewPhotos applicationId="app-1" count={3} label="from the call" />);

    await user.click(screen.getByRole('button', { name: 'Enlarge photo 2 from the call' }));
    const dialog = screen.getByRole('dialog', { name: 'Photo 2 from the call' });
    expect(dialog).toBeVisible();
    expect(screen.getByText('2 of 3')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Next photo' }));
    expect(screen.getByText('3 of 3')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Next photo' }));
    expect(screen.getByText('1 of 3')).toBeVisible();
    await user.keyboard('{ArrowLeft}');
    expect(screen.getByText('3 of 3')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('has no arrows for a single photo', async () => {
    const user = userEvent.setup();
    render(<InterviewPhotos applicationId="app-1" count={1} label="from the call" />);

    await user.click(screen.getByRole('button', { name: /enlarge/i }));
    expect(screen.getByRole('dialog')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Next photo' })).not.toBeInTheDocument();
  });
});
