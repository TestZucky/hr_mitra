import type { ReactNode } from 'react';
import { Phone } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { InterviewState } from '../useInterview';
import { answerMark, callScore, RESULT } from '../interviewResult';

/**
 * The telephonic round on the overview: where it stands and, once scored, the
 * summary and each question's mark. The recording, the answers and the resend
 * are on the Telephonic round tab, this only says whether to go there.
 */
export function InterviewDigestCard({
  state,
  onOpen,
  className,
}: {
  state: InterviewState;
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
  else
    body = (
      <>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className={cn(
              'inline-block rounded-full border px-2.5 py-0.5 text-[12px] font-medium',
              RESULT[interview.result].tone,
            )}
          >
            {RESULT[interview.result].label}
          </span>
          {callScore(interview) !== null && (
            <span className="text-[13.5px] font-semibold text-ink tabular-nums">
              Score: {callScore(interview)}/100
            </span>
          )}
        </div>
        {interview.summary && (
          <div className="mt-3 rounded-control bg-surface-muted px-3 py-2.5">
            <h3 className="text-[12px] font-semibold text-ink">Summary</h3>
            <p className="mt-0.5 text-[12.5px] leading-[1.55] text-ink-body">{interview.summary}</p>
          </div>
        )}
        <ol className="mt-3 flex flex-col gap-2.5">
          {(interview.answers ?? []).map((answer, index) => (
            <li key={index} className="flex items-start gap-3 text-[12.5px]">
              <span className="w-6 shrink-0 font-medium text-ink-subtle">Q{index + 1}</span>
              <span className="min-w-0 flex-1">
                <span className="block font-medium text-ink">{answer.question}</span>
                <span className="mt-0.5 line-clamp-2 block text-ink-muted">
                  {answer.answered ? answer.answer : 'Not answered'}
                </span>
              </span>
              <span className="shrink-0 font-medium text-ink-muted tabular-nums">
                {answerMark(answer)}
              </span>
            </li>
          ))}
        </ol>
      </>
    );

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
        Open the telephonic round →
      </button>
    </Card>
  );
}
