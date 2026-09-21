import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { ApiError, ErrorCode } from '@/lib/api';
import { paths } from '@/routes/paths';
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
      await login(email, password);
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas px-4 py-8">
      <div className="w-full max-w-[360px]">
        <BrandMark size="lg" className="mb-10 justify-center" />

        <Card className="p-6 sm:p-8">
          <h1 className="mb-1.5 text-[18px] font-semibold tracking-[-0.3px] text-ink">Sign in</h1>
          <p className="mb-6 text-[13px] text-ink-muted">Enter your credentials to continue.</p>

          <form onSubmit={handleSubmit}>
            <FormField label="Work email" className="mb-4">
              <Input
                type="email"
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@company.com"
                required
              />
            </FormField>
            <FormField label="Password" className="mb-6">
              <Input
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="••••••••"
                required
              />
            </FormField>
            {error && (
              <p
                // `alert`, so a screen reader announces it when it appears —
                // the message is the whole outcome of pressing the button.
                role="alert"
                className="mb-4 rounded-md border border-reject-line bg-reject-tint px-3 py-2.5 text-[13px] text-reject"
              >
                {error}
              </p>
            )}
            <Button type="submit" size="lg" disabled={isSubmitting}>
              {isSubmitting ? 'Signing in…' : 'Sign in'}
            </Button>
          </form>
        </Card>

        <p className="mt-5 text-center text-[13px] text-ink-muted">
          New here?{' '}
          <Link to={paths.signup} className="font-medium text-primary">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}
