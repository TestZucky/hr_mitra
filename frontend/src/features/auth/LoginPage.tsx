import { MailWarning, ShieldCheck } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { PasswordField } from '@/components/ui/PasswordField';
import { ApiError, ErrorCode } from '@/lib/api';
import { paths } from '@/routes/paths';
import { resendVerification } from './api';
import { AuthPending } from './AuthPending';
import { useAuth } from './useAuth';

const REFUSED_FALLBACK = 'Email or password is incorrect.';

/** "5 minutes", "40 seconds" — rounded up, because telling somebody to come back
 * in 4 minutes when it is really 4 and a half sends them back to a refusal. */
function waitFor(seconds: number): string {
  if (seconds < 60) return `${Math.ceil(seconds)} seconds`;
  const minutes = Math.ceil(seconds / 60);
  return minutes === 1 ? 'a minute' : `${minutes} minutes`;
}

/**
 * What to tell someone whose sign-in did not work.
 *
 * **A wrong password, an unknown address and a locked account are one answer**,
 * because the API gives one answer: saying which would turn lockout into a way
 * to ask whether an address has an account. The server's own wording is used
 * where there is one, so the message stays in step with it.
 *
 * The 429 is the exception and the one worth telling apart — it is the reason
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
  // Separate from `error`, because it is not a refusal to read and dismiss —
  // it is a different screen with something to do on it.
  const [unverified, setUnverified] = useState<string | null>(null);
  // An owner's password was right and a code is on its way (D22).
  const [challengeId, setChallengeId] = useState<string | null>(null);

  // Nothing is known about the session yet. Rendering the form here would show
  // it for a moment to somebody who is already signed in, and then redirect.
  if (status === 'checking') return <AuthPending />;

  if (isAuthenticated) {
    const from = (location.state as { from?: string } | null)?.from;
    return <Navigate to={from ?? paths.jobs} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      const outcome = await login(email, password);
      if (outcome.codeRequired) setChallengeId(outcome.challengeId);
    } catch (cause) {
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

        {challengeId ? (
          <EnterCode
            email={email}
            challengeId={challengeId}
            onBack={() => {
              setChallengeId(null);
              setPassword('');
            }}
          />
        ) : unverified ? (
          <ConfirmFirst email={unverified} onBack={() => setUnverified(null)} />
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
                className="mb-7"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Your password"
                required
              />
              {error && (
                <p
                  // `alert`, so a screen reader announces it when it appears —
                  // the message is the whole outcome of pressing the button.
                  role="alert"
                  className="mb-4 rounded-control border border-reject-line bg-reject-tint px-3.5 py-3 text-[13px] text-reject"
                >
                  {error}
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

type Sending = 'idle' | 'sending' | 'sent';

/**
 * What replaces the form when the password was right and the address is not
 * confirmed.
 *
 * **A screen, not a red line under the button.** This is the one refusal with
 * something to do about it, and the thing to do — get the link sent again — is
 * a button, not an instruction to go and find an email from three weeks ago.
 * The endpoint takes the address because there is no session to take it from:
 * this person has just been refused one.
 */
function ConfirmFirst({ email, onBack }: { email: string; onBack: () => void }) {
  const [state, setState] = useState<Sending>('idle');
  const [problem, setProblem] = useState<string | null>(null);

  const resend = async () => {
    setState('sending');
    setProblem(null);
    try {
      await resendVerification(email);
      setState('sent');
    } catch (cause) {
      setState('idle');
      if (cause instanceof ApiError && cause.code === ErrorCode.tooManyRequests) {
        setProblem(
          cause.retryAfterSeconds === undefined
            ? 'Too many requests. Try again shortly.'
            : `Too many requests. Try again in ${waitFor(cause.retryAfterSeconds)}.`,
        );
        return;
      }
      setProblem('Could not send the link just now. Try again shortly.');
    }
  };

  return (
    <Card className="p-7 sm:p-9">
      <span className="mb-5 flex size-12 items-center justify-center rounded-full bg-review-tint">
        <MailWarning size={22} strokeWidth={1.75} className="text-review" aria-hidden />
      </span>
      <h1 className="text-[19px] font-semibold tracking-[-0.3px] text-ink">
        Confirm your email first
      </h1>
      <p className="mt-2 text-[13px] leading-[1.65] text-ink-muted">
        {state === 'sent' ? (
          <>
            A new link is on its way to <span className="font-medium text-ink">{email}</span>. Open
            it, then come back and sign in.
          </>
        ) : (
          <>
            Your password was right. Before you can sign in, open the link we sent to{' '}
            <span className="font-medium text-ink">{email}</span> — it proves the address is yours.
          </>
        )}
      </p>

      {problem && (
        <p role="alert" className="mt-4 text-[12px] text-reject">
          {problem}
        </p>
      )}

      <div className="mt-6 grid gap-2.5">
        {state !== 'sent' && (
          <Button size="lg" onClick={resend} disabled={state === 'sending'}>
            {state === 'sending' ? 'Sending…' : 'Send the link again'}
          </Button>
        )}
        <Button variant="ghost" size="lg" onClick={onBack}>
          Back to sign in
        </Button>
      </div>
    </Card>
  );
}

/**
 * The second step of an owner's sign-in (T41a, D22): the six digits emailed
 * after a right password. Nothing is signed in until they are accepted.
 *
 * **A new code means signing in again**, which is what "Back to sign in" does:
 * a code is only ever sent after a password, so there is no resend button to
 * turn this screen into a way of mailing somebody codes.
 */
function EnterCode({
  email,
  challengeId,
  onBack,
}: {
  email: string;
  challengeId: string;
  onBack: () => void;
}) {
  const { completeSignIn } = useAuth();
  const [code, setCode] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      // On success the page is signed in and redirects; nothing else to do.
      await completeSignIn(challengeId, code);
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
        This account can open the owner&apos;s pages, so it takes a second step. We sent a 6-digit
        code to <span className="font-medium text-ink">{email}</span>. It is good for 10 minutes.
      </p>

      <form onSubmit={handleSubmit}>
        <FormField label="Sign-in code" className="mb-5" required>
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
