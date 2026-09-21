import { MailWarning } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { ApiError, ErrorCode } from '@/lib/api';
import { resendVerification } from './api';
import { useAuth } from './useAuth';

/**
 * What an unverified HR is told, before they find out by being refused
 * something.
 *
 * Signing in works without a confirmed address — deliberately, so somebody can
 * look around — but creating an opening or uploading a CV does not. Without
 * this the first they hear of it is a 403 on whatever they happened to try,
 * which explains the rule at the worst possible moment.
 *
 * Renders nothing at all for a verified account, which is almost always.
 */

type Sent = 'idle' | 'sending' | 'sent';

/** "5 minutes", "40 seconds" — rounded up, so nobody is sent back early. */
function waitFor(seconds: number): string {
  if (seconds < 60) return `${Math.ceil(seconds)} seconds`;
  const minutes = Math.ceil(seconds / 60);
  return minutes === 1 ? 'a minute' : `${minutes} minutes`;
}

export function UnverifiedBanner() {
  const { user } = useAuth();
  const [state, setState] = useState<Sent>('idle');
  const [error, setError] = useState<string | null>(null);

  if (!user || user.emailVerified) return null;

  const resend = async () => {
    setState('sending');
    setError(null);
    try {
      await resendVerification();
      // The API answers the same whether a link went out or the address was
      // already confirmed, so this says what is true of both.
      setState('sent');
    } catch (cause) {
      setState('idle');
      if (cause instanceof ApiError && cause.code === ErrorCode.tooManyRequests) {
        setError(
          cause.retryAfterSeconds === undefined
            ? 'Too many requests. Try again shortly.'
            : `Too many requests. Try again in ${waitFor(cause.retryAfterSeconds)}.`,
        );
        return;
      }
      setError('Could not send the link. Try again shortly.');
    }
  };

  return (
    <div
      // `status` rather than `alert`: it is true of the whole session rather
      // than the result of something just done, so it should not interrupt.
      role="status"
      className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-review-line bg-review-tint px-4 py-2.5 sm:px-6 lg:px-8"
    >
      <MailWarning size={16} strokeWidth={1.75} className="shrink-0 text-review" aria-hidden />
      <p className="min-w-0 flex-1 text-[13px] text-review">
        {state === 'sent' ? (
          <>
            Check <span className="font-medium">{user.email}</span> for the verification link.
          </>
        ) : (
          <>
            Confirm <span className="font-medium">{user.email}</span> to create openings and upload
            CVs.
          </>
        )}
        {error && <span className="block text-ink-muted">{error}</span>}
      </p>
      {state !== 'sent' && (
        <Button variant="ghost" onClick={resend} disabled={state === 'sending'}>
          {state === 'sending' ? 'Sending…' : 'Resend link'}
        </Button>
      )}
    </div>
  );
}
