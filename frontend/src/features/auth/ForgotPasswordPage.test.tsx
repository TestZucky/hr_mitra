import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { AuthContext, type AuthContextValue } from './authContext';
import { ForgotPasswordPage } from './ForgotPasswordPage';

/**
 * "Forgot password?", for what it decides: an address nobody has is told so,
 * the code and new password go together, a refused
 * password is shown on its field without spending the code, and a new
 * password signs straight in.
 */

const { requestPasswordReset, resetPassword, fetchPasswordRules } = vi.hoisted(() => ({
  requestPasswordReset: vi.fn(),
  resetPassword: vi.fn(),
  fetchPasswordRules: vi.fn(),
}));
vi.mock('./api', () => ({ requestPasswordReset, resetPassword, fetchPasswordRules }));

function renderPage(login: AuthContextValue['login']) {
  const value: AuthContextValue = {
    user: null,
    status: 'signedOut',
    isAuthenticated: false,
    login,
    completeSignIn: vi.fn(),
    logout: vi.fn(),
    applyUser: vi.fn(),
  };
  render(
    <MemoryRouter>
      <AuthContext value={value}>
        <ForgotPasswordPage />
      </AuthContext>
    </MemoryRouter>,
  );
}

async function askForCode() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText(/work email/i), 'asha@northwind.test');
  await user.click(screen.getByRole('button', { name: /send code/i }));
  return user;
}

afterEach(() => {
  vi.useRealTimers();
});

describe('ForgotPasswordPage', () => {
  it('sends the code and new password together, then signs in with it', async () => {
    fetchPasswordRules.mockResolvedValue({ rules: [] });
    requestPasswordReset.mockResolvedValue(undefined);
    resetPassword.mockResolvedValue(undefined);
    const login = vi.fn().mockResolvedValue({ codeRequired: false });
    renderPage(login);

    const user = await askForCode();
    // Not "a code was sent": the API answers the same for every address.
    expect(await screen.findByText(/a 6-digit code is on its way to/i)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/reset code/i), '042917');
    await user.type(screen.getByLabelText(/new password/i), 'Brand-new-pass-1');
    await user.click(screen.getByRole('button', { name: /set new password/i }));

    await waitFor(() => expect(login).toHaveBeenCalled());
    // No site key in tests, so no Turnstile token goes with it.
    expect(requestPasswordReset).toHaveBeenCalledWith('asha@northwind.test', undefined);
    expect(resetPassword).toHaveBeenCalledWith('asha@northwind.test', '042917', 'Brand-new-pass-1');
    expect(login).toHaveBeenCalledWith('asha@northwind.test', 'Brand-new-pass-1');
  });

  it('shows a refused password on its field and keeps the code', async () => {
    fetchPasswordRules.mockResolvedValue({ rules: [] });
    requestPasswordReset.mockResolvedValue(undefined);
    resetPassword.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Request validation failed',
        fieldErrors: [{ field: 'password', message: 'needs a number.' }],
      }),
    );
    const login = vi.fn();
    renderPage(login);

    const user = await askForCode();
    await user.type(await screen.findByLabelText(/reset code/i), '042917');
    await user.type(screen.getByLabelText(/new password/i), 'no-numbers-here');
    await user.click(screen.getByRole('button', { name: /set new password/i }));

    expect(await screen.findByText('needs a number.')).toBeInTheDocument();
    expect(screen.getByLabelText(/reset code/i)).toHaveValue('042917');
    expect(login).not.toHaveBeenCalled();
  });

  it('waits a minute after a code before another can be asked for', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    fetchPasswordRules.mockResolvedValue({ rules: [] });
    requestPasswordReset.mockResolvedValue(undefined);
    renderPage(vi.fn());

    await askForCode();
    expect(await screen.findByRole('button', { name: 'Send a new code in 1:00' })).toBeDisabled();
    act(() => vi.advanceTimersByTime(60_000));

    expect(screen.getByRole('button', { name: 'Send a new code' })).toBeEnabled();
  });

  it('says plainly when nobody has the address, with a way to sign up', async () => {
    fetchPasswordRules.mockResolvedValue({ rules: [] });
    requestPasswordReset.mockRejectedValue(
      new ApiError({ status: 404, code: 'NO_ACCOUNT', message: 'No account with this email.' }),
    );
    renderPage(vi.fn());

    await askForCode();

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('No account with this email.');
    expect(within(alert).getByRole('link', { name: 'Create an account' })).toHaveAttribute(
      'href',
      '/signup',
    );
  });
});
