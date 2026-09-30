import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { ConfirmEmailCode } from './ConfirmEmailCode';

/**
 * The code screen shared by signup and sign-in (D4, revised). What earns a
 * test: only the digits are sent, with the address and the account's details
 * (the account is made from them, D4 revised 2026-09-27); the next step runs only
 * once the code is accepted; a refusal says so and clears the box; a new
 * code is one click away and says the old one is dead; and it waits a minute
 * after the last one, as the server does.
 */

const { verifyEmail, resendVerification } = vi.hoisted(() => ({
  verifyEmail: vi.fn(),
  resendVerification: vi.fn(),
}));
vi.mock('../api', () => ({ verifyEmail, resendVerification }));

const onConfirmed = vi.fn();

function renderScreen({ codeJustSent = false } = {}) {
  render(
    <ConfirmEmailCode
      email="asha@northwind.test"
      details={{ password: 'Typed-at-signup-1', name: 'Asha Menon' }}
      title="Check your inbox"
      intro="A code is on its way."
      onConfirmed={onConfirmed}
      onBack={vi.fn()}
      backLabel="Back to sign in"
      codeJustSent={codeJustSent}
    />,
  );
}

beforeEach(() => {
  verifyEmail.mockReset();
  resendVerification.mockReset();
  onConfirmed.mockReset().mockResolvedValue(undefined);
});

afterEach(() => {
  vi.useRealTimers();
});

describe('ConfirmEmailCode', () => {
  it('sends the digits with the address and the details, then moves on', async () => {
    verifyEmail.mockResolvedValue(undefined);
    renderScreen();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/confirmation code/i), '04 29-17');
    await user.click(screen.getByRole('button', { name: 'Confirm' }));

    expect(verifyEmail).toHaveBeenCalledWith('asha@northwind.test', '042917', {
      password: 'Typed-at-signup-1',
      name: 'Asha Menon',
    });
    expect(onConfirmed).toHaveBeenCalledOnce();
  });

  it('says so when the code is refused, and does not move on', async () => {
    verifyEmail.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'INVALID_CODE',
        message: 'That code is not right, or it has expired. Ask for a new one.',
      }),
    );
    renderScreen();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/confirmation code/i), '111111');
    await user.click(screen.getByRole('button', { name: 'Confirm' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/not right, or it has expired/i);
    expect(screen.getByLabelText(/confirmation code/i)).toHaveValue('');
    expect(onConfirmed).not.toHaveBeenCalled();
  });

  it('sends a new code on request, and says the old one is gone', async () => {
    resendVerification.mockResolvedValue(undefined);
    renderScreen();

    await userEvent.setup().click(screen.getByRole('button', { name: /send a new code/i }));

    // No site key in tests, so no Turnstile token goes with it.
    expect(resendVerification).toHaveBeenCalledWith('asha@northwind.test', undefined);
    expect(await screen.findByText(/no longer works/i)).toBeInTheDocument();
  });

  it('waits a minute after a code before another can be asked for', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    resendVerification.mockResolvedValue(undefined);
    renderScreen({ codeJustSent: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });

    expect(screen.getByRole('button', { name: 'Send a new code in 1:00' })).toBeDisabled();
    act(() => vi.advanceTimersByTime(18_000));
    expect(screen.getByRole('button', { name: 'Send a new code in 0:42' })).toBeDisabled();
    act(() => vi.advanceTimersByTime(42_000));

    await user.click(screen.getByRole('button', { name: 'Send a new code' }));

    expect(resendVerification).toHaveBeenCalledOnce();
    expect(await screen.findByRole('button', { name: /send a new code in 1:00/i })).toBeDisabled();
  });
});
