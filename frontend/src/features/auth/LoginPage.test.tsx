import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { AuthContext, type AuthContextValue } from './authContext';
import { LoginPage } from './LoginPage';

/**
 * The login form, for the one thing it decides on its own: **which message a
 * failure shows**.
 *
 * Not a test of whether the form renders, that is the framework's job, and a
 * test asserting it catches nothing. What it covers is the rule that a wrong
 * password and a locked account read the same, deliberately, and that a 429
 * says how long rather than "shortly".
 *
 * Auth is provided directly rather than through `AuthProvider`: the thing under
 * test is what the page does with what `login` throws, and going through the
 * real provider would mean stubbing `fetch` to arrange it.
 */

const { verifyEmail, resendVerification } = vi.hoisted(() => ({
  verifyEmail: vi.fn(),
  resendVerification: vi.fn(),
}));
vi.mock('./api', () => ({ verifyEmail, resendVerification }));

function renderLogin(
  login: AuthContextValue['login'],
  completeSignIn: AuthContextValue['completeSignIn'] = vi.fn(),
) {
  const value: AuthContextValue = {
    user: null,
    status: 'signedOut',
    isAuthenticated: false,
    login,
    completeSignIn,
    logout: vi.fn(),
    applyUser: vi.fn(),
  };
  render(
    <MemoryRouter>
      <AuthContext value={value}>
        <LoginPage />
      </AuthContext>
    </MemoryRouter>,
  );
}

/**
 * Fill the form and press the button.
 *
 * **Clears first.** `type` appends, so calling this twice would leave the email
 * field holding the address twice over, which is not a valid address, so the
 * browser refuses to submit the form and the second attempt silently never
 * happens. That reads in the test as "the error was not cleared".
 */
async function signIn(password = 'whatever-they-typed') {
  const user = userEvent.setup();
  const email = screen.getByLabelText(/work email/i);
  // Exact, not `/password/i`: the reveal button beside the input is labelled
  // "Show password", so a loose match now finds two things.
  const secret = screen.getByLabelText('Password');
  await user.clear(email);
  await user.type(email, 'asha@northwind.test');
  await user.clear(secret);
  await user.type(secret, password);
  await user.click(screen.getByRole('button', { name: /sign in/i }));
}

function refusedWith(error: unknown) {
  return vi.fn().mockRejectedValue(error);
}

const REFUSAL = new ApiError({
  status: 401,
  code: 'UNAUTHENTICATED',
  message: 'Email or password is incorrect.',
});

describe('LoginPage', () => {
  it('does not prefill anybody', async () => {
    // The demo address used to be here, which is both a bad habit and a
    // fingerprint of the mock this replaced.
    renderLogin(vi.fn());

    expect(screen.getByLabelText(/work email/i)).toHaveValue('');
  });

  it('shows the API refusal as it was written', async () => {
    renderLogin(refusedWith(REFUSAL));

    await signIn();

    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.');
  });

  it('says the same thing for a locked account as for a wrong password', async () => {
    // The API answers both identically on purpose, so a lock never announces
    // itself to whoever set it off. This is here so that a later "helpful"
    // change to the message has to argue with a test.
    renderLogin(refusedWith(REFUSAL));

    await signIn('the-real-password-but-locked');

    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.');
  });

  it('says plainly when nobody has the address, with a way to sign up', async () => {
    renderLogin(
      refusedWith(
        new ApiError({ status: 401, code: 'NO_ACCOUNT', message: 'No account with this email.' }),
      ),
    );

    await signIn();

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('No account with this email.');
    expect(within(alert).getByRole('link', { name: 'Create an account' })).toHaveAttribute(
      'href',
      '/signup',
    );
  });

  it('turns a 429 into how long to wait', async () => {
    renderLogin(
      refusedWith(
        new ApiError({
          status: 429,
          code: 'TOO_MANY_REQUESTS',
          message: 'Too many attempts. Try again shortly.',
          retryAfterSeconds: 279,
        }),
      ),
    );

    await signIn();

    // 279 seconds rounds up: telling somebody 4 minutes sends them back to a
    // refusal half a minute early.
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Too many attempts. Try again in 5 minutes.',
    );
  });

  it('counts a short wait in seconds', async () => {
    renderLogin(
      refusedWith(
        new ApiError({
          status: 429,
          code: 'TOO_MANY_REQUESTS',
          message: 'Too many attempts.',
          retryAfterSeconds: 40,
        }),
      ),
    );

    await signIn();

    expect(await screen.findByRole('alert')).toHaveTextContent('40 seconds');
  });

  it('keeps the server wording when a 429 does not say how long', async () => {
    // `Retry-After` is exposed through CORS, and an environment that forgets to
    // would otherwise leave the message reading "try again in undefined".
    renderLogin(
      refusedWith(
        new ApiError({
          status: 429,
          code: 'TOO_MANY_REQUESTS',
          message: 'Too many attempts. Try again shortly.',
        }),
      ),
    );

    await signIn();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Too many attempts. Try again shortly.',
    );
  });

  it('says something usable when the API cannot be reached', async () => {
    renderLogin(
      refusedWith(
        new ApiError({
          status: 0,
          code: 'NETWORK_FAILURE',
          message: 'Could not reach the server. Check your connection and try again.',
        }),
      ),
    );

    await signIn();

    expect(await screen.findByRole('alert')).toHaveTextContent(/could not reach the server/i);
  });

  it('does not show a raw exception to the user', async () => {
    // Anything that is not an `ApiError` is a bug on this side, and its message
    // is for a developer.
    renderLogin(refusedWith(new TypeError('x.map is not a function')));

    await signIn();

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Something went wrong. Please try again.');
    expect(alert).not.toHaveTextContent('map');
  });

  it('lets you look at what you typed', async () => {
    // The reveal is on sign-in and not only on signup: a wrong password and a
    // mistyped one are refused with the same sentence, so checking it is the
    // difference between one attempt and three.
    renderLogin(vi.fn());
    const user = userEvent.setup();

    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password');
    await user.click(screen.getByRole('button', { name: /show password/i }));

    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'text');
  });

  it('asks for the emailed code when the address was never confirmed, then signs in', async () => {
    // The one refusal with something to do about it, so it gets a screen, and
    // since D4 was revised, the thing to do is type a code, then go straight in.
    const login = vi
      .fn()
      .mockRejectedValueOnce(
        new ApiError({
          status: 403,
          code: 'EMAIL_NOT_VERIFIED',
          message: 'Confirm your email address to sign in.',
        }),
      )
      .mockResolvedValueOnce({ codeRequired: false });
    verifyEmail.mockResolvedValue(undefined);
    renderLogin(login);

    await signIn('the-right-password');

    expect(await screen.findByText(/confirm your email first/i)).toBeInTheDocument();
    // The address they typed, so they can see which inbox to open.
    expect(screen.getByText('asha@northwind.test')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /send a new code/i })).toBeInTheDocument();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/confirmation code/i), '042917');
    await user.click(screen.getByRole('button', { name: 'Confirm' }));

    await waitFor(() => expect(login).toHaveBeenCalledTimes(2));
    // With the password just typed: it is the one the account keeps.
    expect(verifyEmail).toHaveBeenCalledWith('asha@northwind.test', '042917', {
      password: 'the-right-password',
    });
    expect(login).toHaveBeenLastCalledWith('asha@northwind.test', 'the-right-password');
  });

  it('clears the previous message when the next attempt is made', async () => {
    const login = vi
      .fn()
      .mockRejectedValueOnce(REFUSAL)
      .mockResolvedValueOnce({ codeRequired: false });
    renderLogin(login);

    await signIn();
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await signIn('the-right-one');

    // `waitFor`, because the submit handler clears the message and then awaits:
    // the assertion would otherwise run in the gap and read the old one.
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
  });

  it('asks an owner for the emailed code, and sends it with the challenge', async () => {
    // D22: an owner's right password opens nothing until the code comes back.
    const login = vi
      .fn()
      .mockResolvedValue({ codeRequired: true, challengeId: 'challenge-1', canRemember: false });
    const completeSignIn = vi.fn().mockResolvedValue(undefined);
    renderLogin(login, completeSignIn);

    await signIn('the-right-password');

    expect(await screen.findByText(/check your email/i)).toBeInTheDocument();
    // Asked every time, so remembering is not offered.
    expect(screen.queryByLabelText(/remember this device/i)).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/sign-in code/i), '04 29-17');
    await user.click(screen.getByRole('button', { name: /verify and sign in/i }));

    // Only the digits go, whatever was pasted around them.
    expect(completeSignIn).toHaveBeenCalledWith('challenge-1', '042917', false);
  });

  it('asks for the code on a new device and remembers it unless unticked', async () => {
    const login = vi
      .fn()
      .mockResolvedValue({ codeRequired: true, challengeId: 'challenge-1', canRemember: true });
    const completeSignIn = vi.fn().mockResolvedValue(undefined);
    renderLogin(login, completeSignIn);

    await signIn('the-right-password');

    expect(await screen.findByText(/do not recognise this device/i)).toBeInTheDocument();
    const remember = screen.getByLabelText(/remember this device/i);
    expect(remember).toBeChecked();
    const user = userEvent.setup();
    await user.click(remember);
    await user.type(screen.getByLabelText(/sign-in code/i), '042917');
    await user.click(screen.getByRole('button', { name: /verify and sign in/i }));

    expect(completeSignIn).toHaveBeenCalledWith('challenge-1', '042917', false);
  });

  it('says so when the code is refused, and lets them start again', async () => {
    const login = vi
      .fn()
      .mockResolvedValue({ codeRequired: true, challengeId: 'challenge-1', canRemember: true });
    const completeSignIn = vi.fn().mockRejectedValue(
      new ApiError({
        status: 401,
        code: 'UNAUTHENTICATED',
        message: 'That code is not right, or it has expired. Sign in again for a new one.',
      }),
    );
    renderLogin(login, completeSignIn);
    await signIn('the-right-password');
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText(/sign-in code/i), '111111');
    await user.click(screen.getByRole('button', { name: /verify and sign in/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/not right, or it has expired/i);
    await user.click(screen.getByRole('button', { name: /back to sign in/i }));
    expect(screen.getByLabelText('Password')).toHaveValue('');
  });
});
