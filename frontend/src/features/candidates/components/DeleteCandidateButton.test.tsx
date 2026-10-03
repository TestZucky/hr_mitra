import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { DeleteCandidateButton } from './DeleteCandidateButton';

const { deleteApplication } = vi.hoisted(() => ({ deleteApplication: vi.fn() }));
vi.mock('../api', () => ({ deleteApplication }));

afterEach(() => deleteApplication.mockReset());

function renderButton() {
  render(
    <MemoryRouter initialEntries={['/applications/app-1']}>
      <Routes>
        <Route
          path="/applications/app-1"
          element={<DeleteCandidateButton applicationId="app-1" name="Priya" backTo="/jobs/j-1" />}
        />
        <Route path="/jobs/j-1" element={<p>The opening</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('DeleteCandidateButton', () => {
  it('warns first, and deletes nothing when the HR cancels', async () => {
    renderButton();

    await userEvent.click(screen.getByRole('button', { name: 'Delete Priya' }));

    expect(screen.getByText('This cannot be undone.')).toBeVisible();
    expect(screen.getByText('Credits already used on them are not given back.')).toBeVisible();

    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(deleteApplication).not.toHaveBeenCalled();
  });

  it('deletes on confirm and goes back to the opening', async () => {
    deleteApplication.mockResolvedValue(undefined);
    renderButton();

    await userEvent.click(screen.getByRole('button', { name: 'Delete Priya' }));
    await userEvent.click(screen.getByRole('button', { name: 'Delete candidate' }));

    expect(deleteApplication).toHaveBeenCalledWith('app-1');
    expect(await screen.findByText('The opening')).toBeVisible();
  });

  it('says why when the server refuses', async () => {
    deleteApplication.mockRejectedValue(
      new ApiError({
        status: 409,
        code: 'STILL_SCREENING',
        message: 'This CV is still being screened.',
      }),
    );
    renderButton();

    await userEvent.click(screen.getByRole('button', { name: 'Delete Priya' }));
    await userEvent.click(screen.getByRole('button', { name: 'Delete candidate' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('still being screened');
  });
});
