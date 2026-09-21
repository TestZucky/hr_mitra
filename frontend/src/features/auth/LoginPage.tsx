import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { currentUser } from '@/mocks';
import { paths } from '@/routes/paths';
import { useAuth } from './useAuth';

export function LoginPage() {
  const { isAuthenticated, login } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState(currentUser.email);
  const [password, setPassword] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (isAuthenticated) {
    const from = (location.state as { from?: string } | null)?.from;
    return <Navigate to={from ?? paths.jobs} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    try {
      await login(email, password);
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
