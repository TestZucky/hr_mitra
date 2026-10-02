import { Check, Flag } from 'lucide-react';
import { useId, useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { Textarea } from '@/components/ui/FormControls';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { sendReport, type ReportTopic } from './api';

/**
 * What the report is about, in the dialog's title, and the reasons offered as
 * buttons. **Buttons first, typing optional**: most people will not write a
 * paragraph about a wrong answer, but they will press "Missed a skill".
 */
const TOPICS: Record<ReportTopic, { title: string; reasons: string[] }> = {
  JOB_EXTRACTION: {
    title: 'Report a problem with the job summary',
    reasons: [
      'Missed a requirement',
      'Added something not in the JD',
      'Wrong experience',
      'Wrong location or pay',
      'Could not read the JD',
    ],
  },
  CV_EXTRACTION: {
    title: 'Report a problem with the CV details',
    reasons: [
      'Wrong name or contact',
      'Email or phone missing',
      'Wrong experience',
      'Missed skills',
      'Wrong education',
      'Could not read the CV',
    ],
  },
  CV_SCREENING: {
    title: 'Report a problem with this screening',
    reasons: [
      'Match is too high',
      'Match is too low',
      'Marked missing but it is in the CV',
      'Wrong verdict',
    ],
  },
  PRESCREEN_QUESTIONS: {
    title: 'Report a problem with these questions',
    reasons: ['Not relevant to the role', 'Repeats the CV', 'Too generic', 'Wrong language'],
  },
  INTERVIEW: {
    title: 'Report a problem with this interview',
    reasons: [
      'Wrong result',
      'Transcript is wrong',
      'Recording did not play',
      'Candidate could not join',
      'AI asked the wrong questions',
      'Photos missing or wrong',
    ],
  },
  GENERAL: {
    title: 'Report a problem',
    reasons: ['Something is broken', 'Something is slow', 'Something is confusing', 'Idea'],
  },
};

interface ReportButtonProps {
  topic: ReportTopic;
  subjectId?: string;
  /** What the button says. Short, it sits in a card's corner. */
  label?: string;
  className?: string;
}

/** A quiet "Report" in the corner of anything a model produced. */
export function ReportButton({ topic, subjectId, label = 'Report', className }: ReportButtonProps) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        variant="quiet"
        size="sm"
        onClick={() => setOpen(true)}
        className={cn('gap-1', className)}
        aria-label={TOPICS[topic].title}
      >
        <Flag size={12} strokeWidth={2} aria-hidden />
        {label}
      </Button>
      {open && <ReportDialog topic={topic} subjectId={subjectId} onClose={() => setOpen(false)} />}
    </>
  );
}

interface ReportDialogProps {
  topic: ReportTopic;
  subjectId?: string;
  onClose: () => void;
}

/** Mounted only while open, so every report starts from nothing. */
export function ReportDialog({ topic, subjectId, onClose }: ReportDialogProps) {
  const { title, reasons } = TOPICS[topic];
  const titleId = useId();
  const [reason, setReason] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const [state, setState] = useState<'editing' | 'sending' | 'sent'>('editing');
  const [error, setError] = useState<string | null>(null);

  const canSend = (reason !== null || message.trim() !== '') && state === 'editing';

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSend) return;
    setState('sending');
    setError(null);
    try {
      await sendReport({
        topic,
        subjectId,
        reason: reason ?? undefined,
        message: message.trim() || undefined,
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
      className="top-1/2 left-1/2 w-[min(460px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 rounded-md border border-line/70 bg-surface p-6 shadow-lg"
    >
      {state === 'sent' ? (
        <div className="text-center">
          <span className="mx-auto mb-3 flex size-10 items-center justify-center rounded-full bg-primary-tint text-primary">
            <Check size={20} strokeWidth={2.25} aria-hidden />
          </span>
          <h2 id={titleId} className="text-[16px] font-semibold text-ink">
            Thanks, we are on it
          </h2>
          <p className="mt-1.5 text-[13px] leading-[1.6] text-ink-muted">
            Every report is read by a person, and it helps the AI get this right next time.
          </p>
          <Button className="mt-5" onClick={onClose}>
            Close
          </Button>
        </div>
      ) : (
        <form onSubmit={submit}>
          <h2 id={titleId} className="text-[16px] font-semibold tracking-[-0.2px] text-ink">
            {title}
          </h2>
          <p className="mt-1 text-[13px] text-ink-muted">What went wrong? Pick one, or write.</p>

          <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Reason">
            {reasons.map((option) => (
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
            className="mt-4 min-h-24 text-[13px]"
            placeholder="Anything else? (optional)"
            aria-label="Details"
            maxLength={2000}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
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
            <Button type="submit" disabled={!canSend}>
              {state === 'sending' ? 'Sending…' : 'Send report'}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
