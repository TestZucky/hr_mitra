import type { ReactNode } from 'react';
import { Phone } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { ApplicationStatus } from '@/types';
import type { InterviewState } from '../useInterview';
import { InterviewSummary } from './InterviewSummary';

/**
 * The telephonic round on the overview: where it stands and, once scored, a
 * short summary (2026-10-03), the verdict, score, key points and the model's
 * account, then the way to the detailed report on the Telephonic round tab,
 * where each question, the recording and the resend are.
 */
export function InterviewDigestCard({
  state,
  status: candidateStatus,
  onOpen,
  className,
}: {
  state: InterviewState;
  /** Where the candidate is now, which the verdict says beside the call's. */
  status: ApplicationStatus;
  onOpen: () => void;
  className?: string;
}) {
  const { interview, status } = state;

  let body: ReactNode;
  if (status === 'loading') body = <p className="text-[13px] text-ink-muted">Loading…</p>;
  else if (status === 'error' || interview === null)
    body = <p className="text-[13px] text-ink-muted">No interview to show yet.</p>;
  else if (interview.status !== 'COMPLETED')
    body = (
      <p className="text-[13px] leading-[1.6] text-ink-muted">
        {interview.status === 'INVITED'
          ? 'Link sent. Waiting for the candidate to take the call.'
          : 'The link expired before the candidate completed the interview.'}
      </p>
    );
  else if (interview.result === null)
    body = <p className="text-[13px] text-ink-muted">Completed, being scored.</p>;
  else body = <InterviewSummary interview={interview} status={candidateStatus} compact />;

  const scored = status === 'ready' && interview?.result != null;

  return (
    <Card className={cn('p-4 sm:p-5', className)}>
      <div className="mb-3 flex items-center gap-2">
        <Phone size={15} strokeWidth={1.75} aria-hidden className="text-primary" />
        <h2 className="text-[13.5px] font-semibold text-ink">Telephonic round</h2>
      </div>
      {body}
      <button
        type="button"
        onClick={onOpen}
        className="mt-4 cursor-pointer text-[12.5px] font-medium text-primary hover:text-primary-hover"
      >
        {scored ? 'See detailed report →' : 'Open the telephonic round →'}
      </button>
    </Card>
  );
}
