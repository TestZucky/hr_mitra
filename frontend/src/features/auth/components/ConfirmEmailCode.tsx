import { MailCheck } from 'lucide-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { ApiError, ErrorCode } from '@/lib/api';
import { resendVerification, verifyEmail, type AccountDetails } from '../api';
import { useHumanCheck } from '../useHumanCheck';
import { resendLabel, useResendWait } from '../useResendWait';
import { waitFor } from '../waitFor';

interface ConfirmEmailCodeProps {
  email: string;
  /** Sent with the code: the account is made, or finished, with these. */
  details: AccountDetails;
  title: string;
  /** What to say above the box, each place has its own reason for being here. */
  intro: ReactNode;
  /** Called once the code is accepted: sign them in, usually. */
  onConfirmed: () => Promise<void>;
  onBack: () => void;
  backLabel: string;
  /** A code went out just before this screen opened, so a new one waits. */
  codeJustSent?: boolean;
}

type Sending = 'idle' | 'sending' | 'sent';

/**
 * Confirm an address with the six digits emailed to it (D4, revised), after
 * signing up, and when sign-in was refused for an unconfirmed address. One
 * screen for both, so the two ways here look and behave the same.
 *
 * **"Send a new code" is here, not a link to somewhere else**: a code expires,
 * and the next one should be a click away from the box it goes in.
 */
export function ConfirmEmailCode({
  email,
  details,
  title,
  intro,
  onConfirmed,
  onBack,
  backLabel,
  codeJustSent = false,
}: ConfirmEmailCodeProps) {
  const [code, setCode] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState<Sending>('idle');
  const wait = useResendWait(codeJustSent);
  const human = useHumanCheck();

  const confirm = async (event: FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await verifyEmail(email, code, details);
      await onConfirmed();
    } catch (cause) {
      setError(problemWith(cause));
      setCode('');
    } finally {
      setIsSubmitting(false);
    }
  };

  const resend = async () => {
    setSending('sending');
    setError(null);
    try {
      await resendVerification(email, human.token);
      setSending('sent');
      setCode('');
      wait.start();
    } catch (cause) {
      setSending('idle');
      setError(problemWith(cause));
    } finally {
      human.spent();
    }
  };

  return (
    <Card className="p-7 sm:p-9">
      <span className="mb-5 flex size-12 items-center justify-center rounded-full bg-primary-tint">
        <MailCheck size={22} strokeWidth={1.75} className="text-primary" aria-hidden />
      </span>
      <h1 className="text-[19px] font-semibold tracking-[-0.3px] text-ink">{title}</h1>
      <p className="mt-2 mb-6 text-[13px] leading-[1.65] text-ink-muted">
        {sending === 'sent' ? (
          <>
            A new code is on its way to <span className="font-medium text-ink">{email}</span>. The
            one before it no longer works.
          </>
        ) : (
          intro
        )}
      </p>

      <form onSubmit={confirm}>
        <FormField label="Confirmation code" className="mb-5" required>
          <Input
            // What phones read to offer the code from the email.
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
        {human.widget}
        <div className="grid gap-2.5">
          <Button type="submit" size="lg" disabled={isSubmitting || code.length !== 6}>
            {isSubmitting ? 'Checking…' : 'Confirm'}
          </Button>
          <Button
            variant="ghost"
            size="lg"
            onClick={resend}
            disabled={sending === 'sending' || wait.secondsLeft > 0 || !human.ready}
          >
            {sending === 'sending' ? 'Sending…' : resendLabel(wait.secondsLeft)}
          </Button>
          <button
            type="button"
            onClick={onBack}
            className="mt-1 cursor-pointer text-[13px] font-medium text-primary hover:underline"
          >
            {backLabel}
          </button>
        </div>
      </form>
    </Card>
  );
}

function problemWith(cause: unknown): string {
  if (!(cause instanceof ApiError)) return 'Something went wrong. Please try again.';
  if (cause.code === ErrorCode.tooManyRequests) {
    return cause.retryAfterSeconds === undefined
      ? 'Too many attempts. Try again shortly.'
      : `Too many attempts. Try again in ${waitFor(cause.retryAfterSeconds)}.`;
  }
  return cause.message || 'Something went wrong. Please try again.';
}
