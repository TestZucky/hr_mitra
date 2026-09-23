import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { VerifyPage } from './VerifyPage';

/**
 * The verification landing page.
 *
 * The rule worth protecting: **every way a link can fail is one answer.** The
 * API refuses an expired, forged and already-consumed link identically, so the
 * page must not invent a distinction it cannot back up — and a later "helpful"
 * message telling somebody their link has expired would be a guess.
 */

const { verifyEmail } = vi.hoisted(() => ({ verifyEmail: vi.fn() }));
vi.mock('./api', () => ({ verifyEmail, MIN_PASSWORD_LENGTH: 8 }));

afterEach(() => verifyEmail.mockReset());

function renderAt(search: string) {
  render(
    <MemoryRouter initialEntries={[`/verify${search}`]}>
      <VerifyPage />
    </MemoryRouter>,
  );
}

describe('VerifyPage', () => {
  it('posts the token from the link and reports success', async () => {
    verifyEmail.mockResolvedValue(undefined);

    renderAt('?token=a-real-token');

    expect(await screen.findByText(/email confirmed/i)).toBeInTheDocument();
    expect(verifyEmail).toHaveBeenCalledWith('a-real-token');
    // Verifying proves the address, not who is at the keyboard — so the way on
    // is still signing in.
    expect(screen.getByRole('link', { name: /sign in/i })).toBeInTheDocument();
  });

  it('says one thing for every way a link can fail', async () => {
    verifyEmail.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'INVALID_TOKEN',
        message: 'This verification link is invalid or has expired.',
      }),
    );

    renderAt('?token=expired-or-forged-or-used');

    expect(await screen.findByText(/this link did not work/i)).toBeInTheDocument();
    expect(screen.getByText(/invalid or has expired/i)).toBeInTheDocument();
  });

  it('sends you somewhere that can actually give you a new link', async () => {
    // It used to say "sign in and we can send you another one", which stopped
    // being true the day signing in started requiring a confirmed address: the
    // sentence described a screen you could no longer reach. Signing in with
    // the right password now lands on "Confirm your email first", which has
    // the button.
    verifyEmail.mockRejectedValue(
      new ApiError({ status: 422, code: 'INVALID_TOKEN', message: 'Invalid.' }),
    );

    renderAt('?token=expired');

    expect(await screen.findByText(/we'll offer you a fresh one/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /go to sign in/i })).toHaveAttribute('href', '/login');
  });

  it('does not ask the API about a link with no token in it', async () => {
    renderAt('');

    expect(await screen.findByText(/this link did not work/i)).toBeInTheDocument();
    // There is nothing to ask about; a request would reach the same refusal
    // more slowly.
    expect(verifyEmail).not.toHaveBeenCalled();
  });

  it('shows it is working while the answer is on its way', () => {
    verifyEmail.mockImplementation(() => new Promise(() => {}));

    renderAt('?token=slow');

    expect(screen.getByText(/confirming your email address/i)).toBeInTheDocument();
  });
});
