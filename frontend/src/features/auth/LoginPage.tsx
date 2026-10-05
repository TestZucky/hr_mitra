import { ShieldCheck } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { PasswordField } from '@/components/ui/PasswordField';
import { ApiError, ErrorCode } from '@/lib/api';
import { paths } from '@/routes/paths';
import { AuthPending } from './AuthPending';
import { ConfirmEmailCode } from './components/ConfirmEmailCode';
import { useAuth } from './useAuth';
import { waitFor } from './waitFor';

const REFUSED_FALLBACK = 'Email or password is incorrect.';

/**
 * What to tell someone whose sign-in did not work.
 *
 * **An unknown address is said plainly** (`NO_ACCOUNT`, decided 2026-09-28),
 * with a link to sign up; a wrong password and a locked account are one
 * answer, so a lock never announces itself. The server's own wording is used
 * where there is one, so the message stays in step with it.
 *
 * The 429 is the exception and the one worth telling apart, it is the reason
 * the form stopped working, and it ends.
 */
function messageFor(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Something went wrong. Please try again.';
  if (error.isNetworkFailure) return error.message;
  if (error.code === ErrorCode.tooManyRequests && error.retryAfterSeconds !== undefined) {
    // The server says "try again shortly"; it knows how long, in `Retry-After`.
    // Somebody told "shortly" has no idea whether to wait ten seconds or a
    // quarter of an hour, and will keep pressing the button.
    return `Too many attempts. Try again in ${waitFor(error.retryAfterSeconds)}.`;
  }
  return error.message || REFUSED_FALLBACK;
}

export function LoginPage() {
  const { status, isAuthenticated, login } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [noAccount, setNoAccount] = useState(false);
  // Separate from `error`, because it is not a refusal to read and dismiss,
  // it is a different screen with something to do on it.
  const [unverified, setUnverified] = useState<string | null>(null);
  // The password was right and a code is on its way: an owner (D22), or a
  // browser not yet remembered.
  const [challenge, setChallenge] = useState<{ id: string; canRemember: boolean } | null>(null);

  // Nothing is known about the session yet. Rendering the form here would show
  // it for a moment to somebody who is already signed in, and then redirect.
  if (status === 'checking') return <AuthPending />;

  if (isAuthenticated) {
    const from = (location.state as { from?: string } | null)?.from;
    return <Navigate to={from ?? paths.overview} replace />;
  }

  // A right password may lead to the code step (D22) rather than in.
  const signInNow = async () => {
    const outcome = await login(email, password);
    if (outcome.codeRequired) {
      setChallenge({ id: outcome.challengeId, canRemember: outcome.canRemember });
    }
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setError(null);
    setNoAccount(false);
    try {
      await signInNow();
    } catch (cause) {
      setNoAccount(cause instanceof ApiError && cause.code === ErrorCode.noAccount);
      if (cause instanceof ApiError && cause.code === ErrorCode.emailNotVerified) {
        // They typed the right password. What is missing is the one thing
        // they can actually fix from here.
        setUnverified(email);
      } else {
        setError(messageFor(cause));
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-[400px] motion-safe:animate-lift-in">
        <Link to={paths.landing} className="mb-8 flex justify-center">
          <BrandMark size="lg" />
        </Link>

        {challenge ? (
          <EnterCode
            email={email}
            challengeId={challenge.id}
            canRemember={challenge.canRemember}
            onBack={() => {
              setChallenge(null);
              setPassword('');
            }}
          />
        ) : unverified ? (
          <ConfirmEmailCode
            email={unverified}
            // The password just typed is the one the account keeps.
            details={{ password }}
            title="Confirm your email first"
            intro={
              <>
                Your password was right. Before you can sign in, enter the code we emailed to{' '}
                <span className="font-medium text-ink">{unverified}</span>. It proves the address is
                yours. Lost it? Send a new one.
              </>
            }
            // Confirmed: sign them in with what they already typed.
            onConfirmed={async () => {
              setUnverified(null);
              await signInNow().catch((cause: unknown) => setError(messageFor(cause)));
            }}
            onBack={() => setUnverified(null)}
            backLabel="Back to sign in"
          />
        ) : (
          <Card className="p-7 sm:p-9">
            <h1 className="text-[19px] font-semibold tracking-[-0.3px] text-ink">Welcome back</h1>
            <p className="mt-1.5 mb-7 text-[13px] text-ink-muted">
              Sign in to your openings and candidates.
            </p>

            <form onSubmit={handleSubmit}>
              <FormField label="Work email" className="mb-4" required>
                <Input
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@company.com"
                  required
                />
              </FormField>
              {/* The reveal is here and not only on signup: a password typed
                  wrong on the way in is refused with the same message as a
                  password that is simply not the right one, so being able to
                  look at what you typed is the difference between one attempt
                  and three. */}
              <PasswordField
                label="Password"
                className="mb-2"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Your password"
                required
              />
              <div className="mb-6 text-right">
                <Link
                  to={paths.forgotPassword}
                  className="text-[13px] font-medium text-primary hover:underline"
                >
                  Forgot password?
                </Link>
              </div>
              {error && (
                <p
                  // `alert`, so a screen reader announces it when it appears,
                  // the message is the whole outcome of pressing the button.
                  role="alert"
                  className="mb-4 rounded-control border border-reject-line bg-reject-tint px-3.5 py-3 text-[13px] text-reject"
                >
                  {error}
                  {noAccount && (
                    <>
                      {' '}
                      <Link to={paths.signup} className="font-medium underline">
                        Create an account
                      </Link>
                    </>
                  )}
                </p>
              )}
              <Button type="submit" size="lg" disabled={isSubmitting}>
                {isSubmitting ? 'Signing in…' : 'Sign in'}
              </Button>
            </form>
          </Card>
        )}

        <p className="mt-6 text-center text-[13px] text-ink-muted">
          New here?{' '}
          <Link to={paths.signup} className="font-medium text-primary hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}

/**
 * The second step of a sign-in (T41a, D22): the six digits emailed after a
 * right password, for an owner every time and for anybody on a browser not
 * yet remembered. Nothing is signed in until they are accepted.
 *
 * **"Remember this device" is ticked by default**, so the HR on their own
 * laptop is asked about once a month; somebody on a shared computer unticks
 * it. An owner is asked every time, so for them it is not offered.
 *
 * **A new code means signing in again**, which is what "Back to sign in" does:
 * a code is only ever sent after a password, so there is no resend button to
 * turn this screen into a way of mailing somebody codes.
 */
function EnterCode({
  email,
  challengeId,
  canRemember,
  onBack,
}: {
  email: string;
  challengeId: string;
  canRemember: boolean;
  onBack: () => void;
}) {
  const { completeSignIn } = useAuth();
  const [code, setCode] = useState('');
  const [remember, setRemember] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      // On success the page is signed in and redirects; nothing else to do.
      await completeSignIn(challengeId, code, canRemember && remember);
    } catch (cause) {
      setError(messageFor(cause));
      setCode('');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Card className="p-7 sm:p-9">
      <span className="mb-5 flex size-12 items-center justify-center rounded-full bg-primary-tint">
        <ShieldCheck size={22} strokeWidth={1.75} className="text-primary" aria-hidden />
      </span>
      <h1 className="text-[19px] font-semibold tracking-[-0.3px] text-ink">Check your email</h1>
      <p className="mt-2 mb-6 text-[13px] leading-[1.65] text-ink-muted">
        {canRemember
          ? 'We do not recognise this device, so we need to check it is you.'
          : "This account can open the owner's pages, so it takes a second step."}{' '}
        We sent a 6-digit code to <span className="font-medium text-ink">{email}</span>. It is good
        for 10 minutes.
      </p>

      <form onSubmit={handleSubmit}>
        <FormField label="Sign-in code" className={canRemember ? 'mb-4' : 'mb-5'} required>
          <Input
            // What phones read to offer the code from the email or a message.
            autoComplete="one-time-code"
            inputMode="numeric"
            pattern="[0-9]{6}"
            maxLength={6}
            value={code}
            onChange={(event) => setCode(event.target.value.replace(/\D/g, ''))}
            placeholder="123456"
            className="text-center text-[18px] tracking-[6px] tabular-nums"
            required
            autoFocus
          />
        </FormField>
        {canRemember && (
          <label className="mb-5 flex items-start gap-2.5 text-[13px] leading-[1.6] text-ink-muted">
            <input
              type="checkbox"
              checked={remember}
              onChange={(event) => setRemember(event.target.checked)}
              className="mt-1"
            />
            <span>
              <strong className="font-medium text-ink">Remember this device</strong> for 30 days.
              Untick on a shared computer.
            </span>
          </label>
        )}
        {error && (
          <p
            role="alert"
            className="mb-4 rounded-control border border-reject-line bg-reject-tint px-3.5 py-3 text-[13px] text-reject"
          >
            {error}
          </p>
        )}
        <div className="grid gap-2.5">
          <Button type="submit" size="lg" disabled={isSubmitting || code.length !== 6}>
            {isSubmitting ? 'Checking…' : 'Verify and sign in'}
          </Button>
          <Button variant="ghost" size="lg" onClick={onBack}>
            Back to sign in
          </Button>
        </div>
      </form>
    </Card>
  );
}
