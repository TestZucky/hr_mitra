import { MailCheck } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Link, Navigate } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { PasswordField } from '@/components/ui/PasswordField';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import { fetchPasswordRules, register } from './api';
import { PasswordRules } from './components/PasswordRules';
import { useAuth } from './useAuth';

/** The fields the API names, in the words this form uses for them. */
const FIELD_LABELS: Record<string, string> = {
  name: 'Your name',
  email: 'Work email',
  password: 'Password',
  companyName: 'Company',
};

export function SignupPage() {
  const { isAuthenticated } = useAuth();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [company, setCompany] = useState('');
  const [password, setPassword] = useState('');
  const [rules, setRules] = useState<string[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submittedTo, setSubmittedTo] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);

  // The rules the server actually applies, so the checklist below cannot drift
  // from them. Silent on failure: the form still works, the server still
  // decides, and the person simply does not get the live ticks.
  useEffect(() => {
    const controller = new AbortController();
    fetchPasswordRules(controller.signal)
      .then((answer) => setRules(answer.rules))
      .catch(() => {});
    return () => controller.abort();
  }, []);

  if (isAuthenticated) {
    return <Navigate to={paths.jobs} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setFieldErrors({});
    setFormError(null);

    try {
      await register({
        name,
        email,
        password,
        // Left out rather than sent empty: the API reads a blank string as an
        // answer somebody gave.
        ...(company.trim() ? { companyName: company.trim() } : {}),
      });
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
    <div className="flex min-h-dvh items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-[400px] motion-safe:animate-lift-in">
        <Link to={paths.landing} className="mb-8 flex justify-center">
          <BrandMark size="lg" />
        </Link>

        {submittedTo ? (
          <Card className="p-7 text-center sm:p-9">
            <span className="mx-auto mb-5 flex size-12 items-center justify-center rounded-full bg-primary-tint">
              <MailCheck size={22} strokeWidth={1.75} className="text-primary" aria-hidden />
            </span>
            <h1 className="mb-2 text-[19px] font-semibold tracking-[-0.3px] text-ink">
              Check your inbox
            </h1>
            {/*
              Deliberately does not say an account was created. The server
              answers the same whether the address was free or already taken —
              telling the caller which would be a way to ask who has an account
              here — so this must not claim more than that.
            */}
            <p className="text-[13px] leading-[1.65] text-ink-muted">
              If <span className="font-medium text-ink">{submittedTo}</span> doesn't already have an
              account, a verification link is on its way to it. You'll need to open that link before
              you can sign in.
            </p>
            <Link
              to={paths.login}
              className="mt-6 inline-block text-[13px] font-medium text-primary hover:underline"
            >
              Back to sign in
            </Link>
          </Card>
        ) : (
          <Card className="p-7 sm:p-9">
            <h1 className="text-[19px] font-semibold tracking-[-0.3px] text-ink">
              Create your account
            </h1>
            <p className="mt-1.5 mb-7 text-[13px] text-ink-muted">
              Set up an account and start screening CVs against your openings.
            </p>

            <form onSubmit={handleSubmit}>
              <FormField label="Your name" className="mb-4" error={fieldErrors.name} required>
                <Input
                  autoComplete="name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="Priya Nair"
                  aria-invalid={fieldErrors.name ? true : undefined}
                  required
                />
              </FormField>
              <FormField label="Work email" className="mb-4" error={fieldErrors.email} required>
                <Input
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@company.com"
                  aria-invalid={fieldErrors.email ? true : undefined}
                  required
                />
              </FormField>
              {/* Optional, and said so on the caption rather than only by the
                  absence of an asterisk — most people will type it while they
                  are already filling a form, and nothing about screening a CV
                  needs to know it. */}
              <FormField
                label="Company (optional)"
                className="mb-4"
                error={fieldErrors.companyName}
                hint="Shown in the app, so you know whose account you are in."
              >
                <Input
                  autoComplete="organization"
                  value={company}
                  onChange={(event) => setCompany(event.target.value)}
                  placeholder="Northwind Technologies"
                  aria-invalid={fieldErrors.companyName ? true : undefined}
                />
              </FormField>
              <PasswordField
                label="Password"
                className="mb-7"
                autoComplete="new-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Something only you would type"
                error={fieldErrors.password}
                required
              >
                <PasswordRules rules={rules} password={password} started={password.length > 0} />
              </PasswordField>

              {formError && (
                <p
                  role="alert"
                  className="mb-4 rounded-control border border-reject-line bg-reject-tint px-3.5 py-3 text-[13px] text-reject"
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

        <p className="mt-6 text-center text-[13px] text-ink-muted">
          Already have an account?{' '}
          <Link to={paths.login} className="font-medium text-primary hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
