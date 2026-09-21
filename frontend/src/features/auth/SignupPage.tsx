import { useId, useState, type FormEvent } from 'react';
import { Eye, EyeOff, MailCheck } from 'lucide-react';
import { Link, Navigate } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { paths } from '@/routes/paths';
import { useAuth } from './useAuth';

/** The backend's own minimum (`MIN_PASSWORD_LENGTH`), so the form says so first. */
const MIN_PASSWORD_LENGTH = 8;

const FAKE_LATENCY_MS = 600;

export function SignupPage() {
  const { isAuthenticated } = useAuth();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [revealPassword, setRevealPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submittedTo, setSubmittedTo] = useState<string | null>(null);
  const passwordId = useId();

  if (isAuthenticated) {
    return <Navigate to={paths.jobs} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    try {
      // Stands in for `POST /auth/register` until T09a wires the API. That
      // endpoint answers 202 with no body and starts no session, which is why
      // this ends on a confirmation rather than signing anybody in.
      await new Promise((resolve) => setTimeout(resolve, FAKE_LATENCY_MS));
      setSubmittedTo(email);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas px-4 py-8">
      <div className="w-full max-w-[360px]">
        <Link to={paths.landing} className="mb-10 flex justify-center">
          <BrandMark size="lg" />
        </Link>

        {submittedTo ? (
          <Card className="p-6 text-center sm:p-8">
            <MailCheck
              size={28}
              strokeWidth={1.5}
              className="mx-auto mb-4 text-primary"
              aria-hidden
            />
            <h1 className="mb-1.5 text-[18px] font-semibold tracking-[-0.3px] text-ink">
              Check your inbox
            </h1>
            {/*
              Deliberately does not say an account was created. The server
              answers the same whether the address was free or already taken —
              telling the caller which would be a way to ask who has an account
              here — so this must not claim more than that.
            */}
            <p className="text-[13px] leading-[1.6] text-ink-muted">
              If <span className="font-medium text-ink">{submittedTo}</span> doesn't already have an
              account, a verification link is on its way to it.
            </p>
            <Link
              to={paths.login}
              className="mt-6 inline-block text-[13px] font-medium text-primary"
            >
              Back to sign in
            </Link>
          </Card>
        ) : (
          <Card className="p-6 sm:p-8">
            <h1 className="mb-1.5 text-[18px] font-semibold tracking-[-0.3px] text-ink">
              Create your account
            </h1>
            <p className="mb-6 text-[13px] text-ink-muted">
              Your first 5 resumes are free. No credit card.
            </p>

            <form onSubmit={handleSubmit}>
              <FormField label="Your name" className="mb-4">
                <Input
                  autoComplete="name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="Priya Nair"
                  required
                />
              </FormField>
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
              {/*
                Not `FormField`, which wraps its children in the `<label>`: the
                reveal button would then be inside it, and the input announces
                as "Password Show password". The label points at the input by
                id instead, so the button is its sibling.
              */}
              <div className="mb-6">
                <label
                  htmlFor={passwordId}
                  className="mb-1.5 block text-[13px] font-medium text-ink"
                >
                  Password
                </label>
                <div className="relative">
                  <Input
                    id={passwordId}
                    type={revealPassword ? 'text' : 'password'}
                    autoComplete="new-password"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder="At least 8 characters"
                    minLength={MIN_PASSWORD_LENGTH}
                    className="pr-10"
                    required
                  />
                  {/*
                    A reveal rather than a second "confirm" field: it catches
                    the same typo, and there is no password reset yet to
                    recover from one that gets through.
                  */}
                  <button
                    type="button"
                    onClick={() => setRevealPassword((shown) => !shown)}
                    aria-label={revealPassword ? 'Hide password' : 'Show password'}
                    aria-controls={passwordId}
                    className="absolute inset-y-0 right-0 flex w-10 cursor-pointer items-center justify-center text-ink-subtle hover:text-ink-muted"
                  >
                    {revealPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>
              <Button type="submit" size="lg" disabled={isSubmitting}>
                {isSubmitting ? 'Creating account…' : 'Create account'}
              </Button>
            </form>
          </Card>
        )}

        <p className="mt-5 text-center text-[13px] text-ink-muted">
          Already have an account?{' '}
          <Link to={paths.login} className="font-medium text-primary">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
