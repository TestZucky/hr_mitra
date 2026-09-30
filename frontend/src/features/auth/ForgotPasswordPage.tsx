import { KeyRound } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { PasswordField } from '@/components/ui/PasswordField';
import { ApiError, ErrorCode } from '@/lib/api';
import { paths } from '@/routes/paths';
import { fetchPasswordRules, requestPasswordReset, resetPassword } from './api';
import { PasswordRules } from './components/PasswordRules';
import { useAuth } from './useAuth';
import { useHumanCheck } from './useHumanCheck';
import { resendLabel, useResendWait } from './useResendWait';
import { waitFor } from './waitFor';

/**
 * "Forgot password?": an emailed code, then a new password, then straight in.
 *
 * **Two steps on one page**, the way signing up confirms an address: the code
 * box is where the person already is, and "Send a new code" is a click from
 * it. An address nobody has is told so on the first step (`NO_ACCOUNT`,
 * decided 2026-09-28), with a link to sign up.
 *
 * Resetting signs the account out everywhere, so the new password is used to
 * sign in at once. An owner (D22) still has their second step, which is the
 * login page's.
 */

const ALERT =
  'mb-4 rounded-control border border-reject-line bg-reject-tint px-3.5 py-3 text-[13px] text-reject';

function messageFor(cause: unknown): string {
  if (!(cause instanceof ApiError)) return 'Something went wrong. Please try again.';
  if (cause.code === ErrorCode.tooManyRequests && cause.retryAfterSeconds !== undefined) {
    return `Too many attempts. Try again in ${waitFor(cause.retryAfterSeconds)}.`;
  }
  return cause.message || 'Something went wrong. Please try again.';
}

export function ForgotPasswordPage() {
  const { isAuthenticated, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [rules, setRules] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [resent, setResent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [noAccount, setNoAccount] = useState(false);
  const [passwordError, setPasswordError] = useState<string | undefined>(undefined);
  const wait = useResendWait();
  const human = useHumanCheck();

  // The rules the server applies, for the live checklist. Silent on failure:
  // the server still decides.
  useEffect(() => {
    const controller = new AbortController();
    fetchPasswordRules(controller.signal)
      .then((answer) => setRules(answer.rules))
      .catch(() => {});
    return () => controller.abort();
  }, []);

  if (isAuthenticated) return <Navigate to={paths.overview} replace />;

  const askForCode = async (event?: FormEvent) => {
    event?.preventDefault();
    const to = sentTo ?? email;
    setBusy(true);
    setError(null);
    setNoAccount(false);
    try {
      await requestPasswordReset(to, human.token);
      if (sentTo) setResent(true);
      setSentTo(to);
      setCode('');
      wait.start();
    } catch (cause) {
      setNoAccount(cause instanceof ApiError && cause.code === ErrorCode.noAccount);
      setError(messageFor(cause));
    } finally {
      setBusy(false);
      human.spent();
    }
  };

  const reset = async (event: FormEvent) => {
    event.preventDefault();
    if (!sentTo) return;
    setBusy(true);
    setError(null);
    setPasswordError(undefined);
    try {
      await resetPassword(sentTo, code, password);
    } catch (cause) {
      const refusedPassword =
        cause instanceof ApiError &&
        cause.fieldErrors.find(({ field }) => field === 'password')?.message;
      if (refusedPassword) setPasswordError(refusedPassword);
      else {
        setError(messageFor(cause));
        setCode('');
      }
      setBusy(false);
      return;
    }
    try {
      const outcome = await login(sentTo, password);
      if (outcome.codeRequired) navigate(paths.login);
    } catch {
      // The password is set; only the sign-in after it failed. The login page
      // is where to try again.
      navigate(paths.login);
    }
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-[400px] motion-safe:animate-lift-in">
        <Link to={paths.landing} className="mb-8 flex justify-center">
          <BrandMark size="lg" />
        </Link>

        <Card className="p-7 sm:p-9">
          <span className="mb-5 flex size-12 items-center justify-center rounded-full bg-primary-tint">
            <KeyRound size={22} strokeWidth={1.75} className="text-primary" aria-hidden />
          </span>

          {sentTo === null ? (
            <>
              <h1 className="text-[19px] font-semibold tracking-[-0.3px] text-ink">
                Reset your password
              </h1>
              <p className="mt-1.5 mb-7 text-[13px] text-ink-muted">
                Enter the email you sign in with, and we&apos;ll send you a 6-digit code.
              </p>
              <form onSubmit={askForCode}>
                <FormField label="Work email" className="mb-6" required>
                  <Input
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    placeholder="you@company.com"
                    required
                    autoFocus
                  />
                </FormField>
                {human.widget}
                {error && (
                  <p role="alert" className={ALERT}>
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
                <Button
                  type="submit"
                  size="lg"
                  disabled={busy || email.trim() === '' || !human.ready}
                >
                  {busy ? 'Sending…' : 'Send code'}
                </Button>
              </form>
            </>
          ) : (
            <>
              <h1 className="text-[19px] font-semibold tracking-[-0.3px] text-ink">
                Choose a new password
              </h1>
              <p className="mt-1.5 mb-6 text-[13px] leading-[1.65] text-ink-muted">
                {resent ? 'A new code is on its way to ' : 'A 6-digit code is on its way to '}
                <span className="font-medium text-ink">{sentTo}</span>
                {resent ? '. The one before it no longer works.' : '. It works for 15 minutes.'}
              </p>
              <form onSubmit={reset}>
                <FormField label="Reset code" className="mb-4" required>
                  <Input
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
                <PasswordField
                  label="New password"
                  className="mb-6"
                  autoComplete="new-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="Something only you would type"
                  error={passwordError}
                  required
                >
                  <PasswordRules rules={rules} password={password} started={password.length > 0} />
                </PasswordField>
                {human.widget}
                {error && (
                  <p role="alert" className={ALERT}>
                    {error}
                  </p>
                )}
                <div className="grid gap-2.5">
                  <Button
                    type="submit"
                    size="lg"
                    disabled={busy || code.length !== 6 || password === ''}
                  >
                    {busy ? 'Saving…' : 'Set new password'}
                  </Button>
                  <Button
                    variant="ghost"
                    size="lg"
                    onClick={() => askForCode()}
                    disabled={busy || wait.secondsLeft > 0 || !human.ready}
                  >
                    {resendLabel(wait.secondsLeft)}
                  </Button>
                </div>
              </form>
            </>
          )}
        </Card>

        <p className="mt-6 text-center text-[13px] text-ink-muted">
          Remembered it?{' '}
          <Link to={paths.login} className="font-medium text-primary hover:underline">
            Back to sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
