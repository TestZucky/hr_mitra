import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { User } from '@/types';
import { AuthContext, type AuthContextValue } from './authContext';
import { UnverifiedBanner } from './UnverifiedBanner';

/**
 * The banner an unverified HR sees. The point of it is timing: without it the
 * first they hear of the rule is a 403 on whatever they happened to try, which
 * explains it at the worst possible moment.
 */

const { resendVerification } = vi.hoisted(() => ({ resendVerification: vi.fn() }));
vi.mock('./api', () => ({ resendVerification }));

afterEach(() => resendVerification.mockReset());

function renderFor(user: User | null) {
  const value: AuthContextValue = {
    user,
    status: user ? 'authenticated' : 'signedOut',
    isAuthenticated: user !== null,
    login: vi.fn(),
    logout: vi.fn(),
  };
  render(
    <AuthContext value={value}>
      <UnverifiedBanner />
    </AuthContext>,
  );
}

const UNVERIFIED: User = {
  name: 'Asha Menon',
  email: 'asha@northwind.test',
  companyName: 'Northwind Analytics',
  emailVerified: false,
};

describe('UnverifiedBanner', () => {
  it('says what cannot be done yet, and to which address', async () => {
    renderFor(UNVERIFIED);

    expect(screen.getByRole('status')).toHaveTextContent(
      /confirm asha@northwind\.test to create openings and upload cvs/i,
    );
  });

  it('shows nothing at all once the address is confirmed', () => {
    renderFor({ ...UNVERIFIED, emailVerified: true });

    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('shows nothing when nobody is signed in', () => {
    renderFor(null);

    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('sends the link again and says where to look', async () => {
    resendVerification.mockResolvedValue(undefined);
    renderFor(UNVERIFIED);

    await userEvent.click(screen.getByRole('button', { name: /resend link/i }));

    expect(await screen.findByText(/check/i)).toHaveTextContent(
      /check asha@northwind\.test for the verification link/i,
    );
    // Nothing more to press: asking again immediately achieves nothing and is
    // what the server's limit is there to stop.
    expect(screen.queryByRole('button', { name: /resend/i })).not.toBeInTheDocument();
  });

  it('says how long to wait when it has been asked too often', async () => {
    resendVerification.mockRejectedValue(
      new ApiError({
        status: 429,
        code: 'TOO_MANY_REQUESTS',
        message: 'Too many attempts. Try again shortly.',
        retryAfterSeconds: 279,
      }),
    );
    renderFor(UNVERIFIED);

    await userEvent.click(screen.getByRole('button', { name: /resend link/i }));

    expect(await screen.findByText(/try again in 5 minutes/i)).toBeInTheDocument();
    // Still offered: the wait ends, and the button is how it is used afterwards.
    expect(screen.getByRole('button', { name: /resend link/i })).toBeInTheDocument();
  });

  it('keeps the offer when sending fails for some other reason', async () => {
    resendVerification.mockRejectedValue(new TypeError('network is down'));
    renderFor(UNVERIFIED);

    await userEvent.click(screen.getByRole('button', { name: /resend link/i }));

    await waitFor(() => expect(screen.getByText(/could not send the link/i)).toBeInTheDocument());
    expect(screen.getByRole('button', { name: /resend link/i })).toBeEnabled();
  });
});
