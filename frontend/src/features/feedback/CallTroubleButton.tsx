import { Check } from 'lucide-react';
import { useId, useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { Input, Textarea } from '@/components/ui/FormControls';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { sendContact } from './api';

const REASONS = [
  'My microphone is not working',
  'I cannot hear the interviewer',
  'The call dropped',
  'The page does not load',
  'Something else',
];

/**
 * "Having trouble?" on the candidate's interview page. The candidate has no
 * account, so this goes through the contact form, naming the interview by
 * its link; the API keeps the interview's id, never the token.
 */
export function CallTroubleButton({ token }: { token: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="cursor-pointer text-[13px] text-ink-muted underline-offset-2 hover:text-ink hover:underline touch:min-h-11"
      >
        Having trouble? Tell us
      </button>
      {open && <CallTroubleDialog token={token} onClose={() => setOpen(false)} />}
    </>
  );
}

function CallTroubleDialog({ token, onClose }: { token: string; onClose: () => void }) {
  const titleId = useId();
  const [reason, setReason] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const [email, setEmail] = useState('');
  const [state, setState] = useState<'editing' | 'sending' | 'sent'>('editing');
  const [error, setError] = useState<string | null>(null);

  const text = [reason, message.trim()].filter(Boolean).join('\n\n');

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!text) return;
    setState('sending');
    setError(null);
    try {
      await sendContact({
        topic: 'INTERVIEW_CALL',
        message: text,
        email: email.trim() || undefined,
        interviewToken: token,
      });
      setState('sent');
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'Could not send. Try again.');
      setState('editing');
    }
  };

  return (
    <Dialog
      open
      onClose={onClose}
      aria-labelledby={titleId}
      className="top-1/2 left-1/2 w-[min(440px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 rounded-md border border-line/70 bg-surface p-6 shadow-lg"
    >
      {state === 'sent' ? (
        <div className="text-center">
          <Check size={24} strokeWidth={2.25} aria-hidden className="mx-auto mb-2 text-primary" />
          <h2 id={titleId} className="text-[16px] font-semibold text-ink">
            Thanks for telling us
          </h2>
          <p className="mt-1.5 text-[13px] leading-[1.6] text-ink-muted">
            You can try the interview again with the same link. It works until you finish.
          </p>
          <Button className="mt-5" onClick={onClose}>
            Close
          </Button>
        </div>
      ) : (
        <form onSubmit={submit}>
          <h2 id={titleId} className="text-[16px] font-semibold text-ink">
            What went wrong?
          </h2>
          <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Reason">
            {REASONS.map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={reason === option}
                onClick={() => setReason(reason === option ? null : option)}
                className={cn(
                  'cursor-pointer rounded-full border px-3 py-1.5 text-[12.5px] transition-colors touch:min-h-10',
                  reason === option
                    ? 'border-primary bg-primary-tint text-primary'
                    : 'border-line text-ink-body hover:border-line-strong hover:bg-surface-muted',
                )}
              >
                {option}
              </button>
            ))}
          </div>
          <Textarea
            className="mt-4 min-h-20 text-[13px]"
            placeholder="Anything else? (optional)"
            aria-label="Details"
            maxLength={1800}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />
          <Input
            type="email"
            className="mt-3 text-[13px]"
            placeholder="Your email, if you would like a reply (optional)"
            aria-label="Your email"
            maxLength={320}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          {error && (
            <p role="alert" className="mt-2 text-[12px] text-reject">
              {error}
            </p>
          )}
          <div className="mt-5 flex justify-end gap-2.5 max-sm:flex-col-reverse">
            <Button variant="ghost" onClick={onClose} disabled={state === 'sending'}>
              Cancel
            </Button>
            <Button type="submit" disabled={!text || state === 'sending'}>
              {state === 'sending' ? 'Sending…' : 'Send'}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
