import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { AuthContext, type AuthContextValue } from './authContext';
import { SignupPage } from './SignupPage';

/**
 * Signing up, for the one thing that changed on 2026-09-27: **the account is
 * made when the code comes back**, so the code step has to send the password,
 * name, company and country the form held. Without them there is no account, and with
 * somebody else's there would be the wrong one.
 */

const { register, verifyEmail, fetchPasswordRules, fetchCountries } = vi.hoisted(() => ({
  register: vi.fn(),
  verifyEmail: vi.fn(),
  fetchPasswordRules: vi.fn(),
  fetchCountries: vi.fn(),
}));
vi.mock('./api', () => ({
  register,
  verifyEmail,
  fetchPasswordRules,
  fetchCountries,
  resendVerification: vi.fn(),
}));

const COUNTRIES = [
  { code: 'IN', name: 'India', offered: true },
  { code: 'KE', name: 'Kenya', offered: false },
];

async function pickCountry(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.click(screen.getByLabelText(/^country/i));
  await user.click(await screen.findByRole('option', { name }));
}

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
    fetchCountries.mockResolvedValue({ countries: COUNTRIES });
    register.mockResolvedValue(undefined);
    verifyEmail.mockResolvedValue(undefined);
    const login = vi.fn().mockResolvedValue({ codeRequired: false });
    renderSignup(login);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/your name/i), 'Asha Menon');
    await user.type(screen.getByLabelText(/work email/i), 'asha@northwind.test');
    await user.type(screen.getByLabelText(/company/i), '  Northwind  ');
    await pickCountry(user, 'Kenya');
    await user.type(screen.getByLabelText(/^password/i), 'Chosen-at-signup-1');
    await user.click(screen.getByRole('button', { name: /create account/i }));

    await user.type(await screen.findByLabelText(/confirmation code/i), '042917');
    await user.click(screen.getByRole('button', { name: 'Confirm' }));

    await waitFor(() => expect(login).toHaveBeenCalled());
    expect(verifyEmail).toHaveBeenCalledWith('asha@northwind.test', '042917', {
      password: 'Chosen-at-signup-1',
      name: 'Asha Menon',
      companyName: 'Northwind',
      country: 'KE',
    });
    expect(login).toHaveBeenCalledWith('asha@northwind.test', 'Chosen-at-signup-1');
  });

  it('says so when the address already has an account, and points to sign in', async () => {
    fetchPasswordRules.mockResolvedValue({ rules: [] });
    fetchCountries.mockResolvedValue({ countries: COUNTRIES });
    register.mockRejectedValue(
      new ApiError({
        status: 409,
        code: 'ACCOUNT_EXISTS',
        message: 'An account with this email already exists.',
      }),
    );
    renderSignup(vi.fn());
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/your name/i), 'Asha Menon');
    await user.type(screen.getByLabelText(/work email/i), 'asha@northwind.test');
    await pickCountry(user, 'India');
    await user.type(screen.getByLabelText(/^password/i), 'Chosen-at-signup-1');
    await user.click(screen.getByRole('button', { name: /create account/i }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('already exists');
    expect(within(alert).getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login');
    // Still on the form: no code is coming.
    expect(screen.queryByLabelText(/confirmation code/i)).not.toBeInTheDocument();
  });
});
