import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from './authContext';
import { SignupPage } from './SignupPage';

/**
 * Signing up, for the one thing that changed on 2026-09-27: **the account is
 * made when the code comes back**, so the code step has to send the password,
 * name and company the form held. Without them there is no account, and with
 * somebody else's there would be the wrong one.
 */

const { register, verifyEmail, fetchPasswordRules } = vi.hoisted(() => ({
  register: vi.fn(),
  verifyEmail: vi.fn(),
  fetchPasswordRules: vi.fn(),
}));
vi.mock('./api', () => ({
  register,
  verifyEmail,
  fetchPasswordRules,
  resendVerification: vi.fn(),
}));

function renderSignup(login: AuthContextValue['login']) {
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
        <SignupPage />
      </AuthContext>
    </MemoryRouter>,
  );
}

describe('SignupPage', () => {
  it('sends the details with the code, then signs in with the same password', async () => {
    fetchPasswordRules.mockResolvedValue({ rules: [] });
    register.mockResolvedValue(undefined);
    verifyEmail.mockResolvedValue(undefined);
    const login = vi.fn().mockResolvedValue({ codeRequired: false });
    renderSignup(login);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/your name/i), 'Asha Menon');
    await user.type(screen.getByLabelText(/work email/i), 'asha@northwind.test');
    await user.type(screen.getByLabelText(/company/i), '  Northwind  ');
    await user.type(screen.getByLabelText(/^password/i), 'Chosen-at-signup-1');
    await user.click(screen.getByRole('button', { name: /create account/i }));

    await user.type(await screen.findByLabelText(/confirmation code/i), '042917');
    await user.click(screen.getByRole('button', { name: 'Confirm' }));

    await waitFor(() => expect(login).toHaveBeenCalled());
    expect(verifyEmail).toHaveBeenCalledWith('asha@northwind.test', '042917', {
      password: 'Chosen-at-signup-1',
      name: 'Asha Menon',
      companyName: 'Northwind',
    });
    expect(login).toHaveBeenCalledWith('asha@northwind.test', 'Chosen-at-signup-1');
  });
});
