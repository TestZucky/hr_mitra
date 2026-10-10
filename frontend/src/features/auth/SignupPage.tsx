import { useEffect, useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Dropdown, FormField, Input } from '@/components/ui/FormControls';
import { PasswordField } from '@/components/ui/PasswordField';
import { ApiError, ErrorCode } from '@/lib/api';
import { paths } from '@/routes/paths';
import { fetchCountries, fetchPasswordRules, register, type CountryOption } from './api';
import { ConfirmEmailCode } from './components/ConfirmEmailCode';
import { PasswordRules } from './components/PasswordRules';
import { useAuth } from './useAuth';
import { useHumanCheck } from './useHumanCheck';

/** The fields the API names, in the words this form uses for them. */
const FIELD_LABELS: Record<string, string> = {
  name: 'Your name',
  email: 'Work email',
  password: 'Password',
  companyName: 'Company',
  country: 'Country',
};

/** Left out rather than sent empty: the API reads a blank string as an answer
 * somebody gave. */
function companyField(company: string): { companyName?: string } {
  return company.trim() ? { companyName: company.trim() } : {};
}

export function SignupPage() {
  const { isAuthenticated, login } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [company, setCompany] = useState('');
  const [countries, setCountries] = useState<CountryOption[]>([]);
  const [country, setCountry] = useState('');
  const [password, setPassword] = useState('');
  const [rules, setRules] = useState<string[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submittedTo, setSubmittedTo] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [accountExists, setAccountExists] = useState(false);
  const human = useHumanCheck();

  // The rules the server actually applies, so the checklist below cannot drift
  // from them. Silent on failure: the form still works, the server still
  // decides, and the person simply does not get the live ticks.
  useEffect(() => {
    const controller = new AbortController();
    fetchPasswordRules(controller.signal)
      .then((answer) => setRules(answer.rules))
      .catch(() => {});
    // Not silent like the rules: without the list there is no country to
    // pick, and the server will refuse the signup without one.
    fetchCountries(controller.signal)
      // No guess at the answer: a browser in India often says "en-US".
      .then((answer) => setCountries(answer.countries))
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setFormError(cause instanceof ApiError ? cause.message : 'Could not load the countries.');
        }
      });
    return () => controller.abort();
  }, []);

  if (isAuthenticated) {
    return <Navigate to={paths.overview} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setFieldErrors({});
    setFormError(null);
    setAccountExists(false);

    try {
      await register({
        name,
        email,
        password,
        ...companyField(company),
        country,
        turnstileToken: human.token,
      });
      // 202 with no body and no session: the code comes next, and signing in
      // after it.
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
        setAccountExists(cause instanceof ApiError && cause.code === ErrorCode.accountExists);
        setFormError(cause instanceof ApiError ? cause.message : 'Something went wrong.');
      }
    } finally {
      setIsSubmitting(false);
      human.spent();
    }
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-[400px] motion-safe:animate-lift-in">
        <Link to={paths.landing} className="mb-8 flex justify-center">
          <BrandMark size="lg" />
        </Link>

        {submittedTo ? (
          <ConfirmEmailCode
            email={submittedTo}
            // The account is made when the code comes back, with these.
            details={{ password, name, ...companyField(company), country }}
            title="Check your inbox"
            codeJustSent
            intro={
              // A taken address never gets here: the API says so on the form
              // (409 `ACCOUNT_EXISTS`), with a link to sign in.
              <>
                We&apos;ve sent a 6-digit code to{' '}
                <span className="font-medium text-ink">{submittedTo}</span>. Enter it here to finish
                signing up.
              </>
            }
            // Confirmed: in with the password just chosen. An owner (D22) has
            // one more step, which is the login page's.
            onConfirmed={async () => {
              const outcome = await login(submittedTo, password);
              if (outcome.codeRequired) navigate(paths.login);
            }}
            onBack={() => navigate(paths.login)}
            backLabel="Back to sign in"
          />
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
                  absence of an asterisk, most people will type it while they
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
              {/* Every country, not only the ones the app works in: an HR
                  elsewhere still signs up, and is told we will reach out
                  once it does (2026-10-11). */}
              <FormField label="Country" className="mb-4" error={fieldErrors.country} required>
                <Dropdown
                  value={countries.find(({ code }) => code === country)?.name ?? ''}
                  onValueChange={(picked) =>
                    setCountry(countries.find(({ name }) => name === picked)?.code ?? '')
                  }
                  options={countries.map(({ name }) => name)}
                  placeholder="Where you are"
                  aria-invalid={fieldErrors.country ? true : undefined}
                />
              </FormField>
              <PasswordField
                label="Password"
                className="mb-7"
                autoComplete="new-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Choose a password"
                error={fieldErrors.password}
                required
              >
                <PasswordRules rules={rules} password={password} started={password.length > 0} />
              </PasswordField>

              {human.widget}
              {formError && (
                <p
                  role="alert"
                  className="mb-4 rounded-control border border-reject-line bg-reject-tint px-3.5 py-3 text-[13px] text-reject"
                >
                  {formError}
                  {accountExists && (
                    <>
                      {' '}
                      <Link to={paths.login} className="font-medium underline">
                        Sign in
                      </Link>{' '}
                      or{' '}
                      <Link to={paths.forgotPassword} className="font-medium underline">
                        reset your password
                      </Link>
                      .
                    </>
                  )}
                </p>
              )}

              <Button type="submit" size="lg" disabled={isSubmitting || !human.ready || !country}>
                {isSubmitting ? 'Creating account…' : 'Create account'}
              </Button>
              <p className="text-center text-[12px] leading-[1.6] text-ink-muted">
                By creating an account you agree to our{' '}
                <Link to={paths.terms} className="text-primary hover:underline">
                  Terms
                </Link>{' '}
                and{' '}
                <Link to={paths.privacy} className="text-primary hover:underline">
                  Privacy Policy
                </Link>
                .
              </p>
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
