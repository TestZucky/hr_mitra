import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { ChangePassword } from './ChangePassword';

/**
 * Changing a password from the profile page: both passwords are sent, a wrong
 * current one is shown on its own field, and success says other devices were
 * signed out.
 */

const { changePassword } = vi.hoisted(() => ({ changePassword: vi.fn() }));
vi.mock('./api', () => ({ changePassword }));
vi.mock('@/features/auth/api', () => ({
  fetchPasswordRules: vi.fn().mockResolvedValue({ rules: [] }),
}));

async function fillAndSave() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText(/current password/i), 'Old-password-1');
  await user.type(screen.getByLabelText(/new password/i), 'New-password-2');
  await user.click(screen.getByRole('button', { name: /change password/i }));
}

describe('ChangePassword', () => {
  it('sends both passwords and says other devices were signed out', async () => {
    changePassword.mockResolvedValue(undefined);
    render(<ChangePassword />);

    await fillAndSave();

    expect(changePassword).toHaveBeenCalledWith('Old-password-1', 'New-password-2');
    expect(await screen.findByRole('status')).toHaveTextContent(/other devices were signed out/i);
    expect(screen.getByLabelText(/current password/i)).toHaveValue('');
  });

  it('shows a wrong current password on its own field', async () => {
    changePassword.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'That is not your current password.',
        fieldErrors: [{ field: 'currentPassword', message: 'That is not your current password.' }],
      }),
    );
    render(<ChangePassword />);

    await fillAndSave();

    expect(await screen.findByText('That is not your current password.')).toBeInTheDocument();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('shows a refused new password on its own field', async () => {
    changePassword.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Choose a password different from your current one.',
        fieldErrors: [
          { field: 'newPassword', message: 'Choose a password different from your current one.' },
        ],
      }),
    );
    render(<ChangePassword />);

    await fillAndSave();

    expect(
      await screen.findByText('Choose a password different from your current one.'),
    ).toBeInTheDocument();
  });

  it('says so when too many wrong passwords have locked the form', async () => {
    changePassword.mockRejectedValue(
      new ApiError({
        status: 429,
        code: 'TOO_MANY_REQUESTS',
        message: 'Too many wrong passwords. Try again in 15 minutes.',
      }),
    );
    render(<ChangePassword />);

    await fillAndSave();

    expect(
      await screen.findByText('Too many wrong passwords. Try again in 15 minutes.'),
    ).toBeInTheDocument();
  });
});
