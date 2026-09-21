import { useId, useState, type FormEvent } from 'react';
import { Eye, EyeOff, MailCheck } from 'lucide-react';
import { Link, Navigate } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import { MIN_PASSWORD_LENGTH, register } from './api';
import { useAuth } from './useAuth';

/** The fields the API names, in the words this form uses for them. */
const FIELD_LABELS: Record<string, string> = {
  name: 'Your name',
  email: 'Work email',
  password: 'Password',
};

export function SignupPage() {
  const { isAuthenticated } = useAuth();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [revealPassword, setRevealPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submittedTo, setSubmittedTo] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const passwordId = useId();
  const passwordHintId = useId();

  if (isAuthenticated) {
    return <Navigate to={paths.jobs} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setFieldErrors({});
    setFormError(null);

    try {
      await register(name, email, password);
      // 202 with no body and no session, which is why this ends on a
      // confirmation rather than signing anybody in.
      setSubmittedTo(email);
    } catch (cause) {
      if (cause instanceof ApiError && cause.fieldErrors.length > 0) {
        setFieldErrors(
          Object.fromEntries(cause.fieldErrors.map(({ field, message }) => [field, message])),
        );
        setFormError(
          `Check ${cause.fieldErrors.map(({ field }) => FIELD_LABELS[field] ?? field).join(', ')}.`,
        );
      } else {
        setFormError(cause instanceof ApiError ? cause.message : 'Something went wrong.');
      }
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
              <FormField label="Your name" className="mb-4" error={fieldErrors.name}>
                <Input
                  autoComplete="name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="Priya Nair"
                  required
                />
              </FormField>
              <FormField label="Work email" className="mb-4" error={fieldErrors.email}>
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
                    aria-describedby={passwordHintId}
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
                {/* Under the field, not only in the placeholder: a placeholder
                    is gone the moment somebody starts typing, which is exactly
                    when the rule is worth reading. */}
                <p id={passwordHintId} className="mt-1.5 text-[12px] text-ink-muted">
                  At least {MIN_PASSWORD_LENGTH} characters. Longer is better than complicated.
                </p>
                {fieldErrors.password && (
                  <p role="alert" className="mt-1 text-[12px] text-reject">
                    {fieldErrors.password}
                  </p>
                )}
              </div>

              {formError && (
                <p
                  role="alert"
                  className="mb-4 rounded-md border border-reject-line bg-reject-tint px-3 py-2.5 text-[13px] text-reject"
                >
                  {formError}
                </p>
              )}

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
