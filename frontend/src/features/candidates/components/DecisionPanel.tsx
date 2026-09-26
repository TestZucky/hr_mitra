import { Check, Loader, Phone, X, type LucideIcon } from 'lucide-react';
import { useState } from 'react';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import { ApiError, ErrorCode } from '@/lib/api';
import type { ApplicationDetail, HrVerdict } from '@/types';
import { decide } from '../api';

/**
 * The next step for a candidate, and only where there is one to take (D23).
 *
 * | Where they are | What is offered |
 * | --- | --- |
 * | AI analysis done, **REVIEW** | Move to telephonic round · Reject |
 * | **Telephonic round** | Move to physical interview · Reject |
 * | anything else | nothing |
 *
 * A PASS has already moved on to the telephonic round by itself, a REJECT is
 * out, and the physical interview and a rejection are where the product
 * stops — so none of those has anything to press. The API enforces the same
 * steps (409 `NOT_A_NEXT_STEP` / `AI_REJECTED`); this only declines to offer
 * what it would refuse.
 *
 * **Every decision carries the copy it was made from.** The same HR may have
 * this candidate open in two tabs, or on a laptop and a phone — and a
 * screening can land while the page sits open. Sending the `updatedAt` they
 * were looking at is what makes the second decision a **409 they are told
 * about** rather than one that silently overwrites the first (T19.2). When
 * that happens the page takes the server's sentence as written and reloads
 * underneath it.
 *
 * **`bare` drops the card and the heading**: it sits in the candidate's own
 * name area, under the badge that says where they are.
 */

interface Choice {
  verdict: HrVerdict;
  label: string;
  icon: LucideIcon;
  /** Moving somebody on is what this page is for, so it leads. */
  variant: 'primary' | 'ghost';
}

const REJECT: Choice = { verdict: 'REJECTED', label: 'Reject', icon: X, variant: 'ghost' };

/** What can be pressed for this candidate, as they stand now. */
function nextSteps(application: ApplicationDetail): Choice[] {
  if (application.status === 'SCREENED' && application.screening?.decision === 'REVIEW') {
    return [
      {
        verdict: 'TELEPHONIC_ROUND',
        label: 'Move to telephonic round',
        icon: Phone,
        variant: 'primary',
      },
      REJECT,
    ];
  }
  if (application.status === 'TELEPHONIC_ROUND') {
    return [
      {
        verdict: 'SHORTLISTED',
        label: 'Move to physical interview',
        icon: Check,
        variant: 'primary',
      },
      REJECT,
    ];
  }
  return [];
}

interface DecisionPanelProps {
  application: ApplicationDetail;
  className?: string;
  /** Just the buttons: no card, no heading. */
  bare?: boolean;
  /** The AI interview has no result yet: the step out of the telephonic round
   * waits for it (the API refuses it too, `INTERVIEW_PENDING`). */
  awaitingInterview?: boolean;
  /** The application as it stands after a decision — the server sends the whole
   * thing back, so nothing here has to guess what changed. */
  onDecided: (application: ApplicationDetail) => void;
  /** Ask for the candidate again. Called after a conflict, so what is on screen
   * is what the other tab left behind. */
  onStale: () => void;
}

export function DecisionPanel({
  application,
  onDecided,
  onStale,
  className,
  bare = false,
  awaitingInterview = false,
}: DecisionPanelProps) {
  // Which verdict is in flight, so only the button that was pressed spins.
  const [deciding, setDeciding] = useState<HrVerdict | null>(null);
  const [error, setError] = useState<string | null>(null);

  const choices = nextSteps(application);

  const choose = (verdict: HrVerdict) => {
    setDeciding(verdict);
    setError(null);
    decide(application.id, verdict, application.updatedAt)
      .then(onDecided)
      .catch((cause: unknown) => {
        const failure =
          cause instanceof ApiError
            ? cause
            : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' });
        setError(failure.message);
        // The server's own sentence says to reload; doing it for them is the
        // difference between a warning and a dead end.
        if (failure.code === ErrorCode.staleApplication) onStale();
      })
      .finally(() => setDeciding(null));
  };

  const buttons = (
    <>
      <div className={cn('flex flex-wrap gap-2', bare && 'justify-end')}>
        {choices.map((choice) => {
          const Icon = choice.icon;
          return (
            <button
              key={choice.verdict}
              type="button"
              className={cn(buttonStyles({ variant: choice.variant }), 'font-medium')}
              onClick={() => choose(choice.verdict)}
              // Both, so a second click cannot race the first — and the token
              // the first one sent is stale the moment it lands.
              disabled={deciding !== null}
            >
              {deciding === choice.verdict ? (
                <Loader size={14} strokeWidth={2} className="animate-spin" />
              ) : (
                <Icon size={14} strokeWidth={2} />
              )}
              {choice.label}
            </button>
          );
        })}
      </div>

      {error !== null && (
        <p
          role="alert"
          className={cn('mt-3 text-[12px] leading-[1.6] text-review', bare && 'text-right')}
        >
          {error}
        </p>
      )}
    </>
  );

  if (choices.length === 0) return null;
  // In the telephonic round, the step out waits for the AI interview's result.
  if (application.status === 'TELEPHONIC_ROUND' && awaitingInterview) {
    return (
      <p className={cn('text-[12px] text-ink-muted', bare && 'text-right', className)}>
        Waiting for the AI interview result
      </p>
    );
  }
  if (bare) return <div className={className}>{buttons}</div>;

  return (
    <Card className={cn('mb-4 p-4 sm:p-5', className)}>
      <h2 className="text-[13px] font-medium text-ink">Your decision</h2>
      <p className="mt-0.5 mb-3 text-[12px] text-ink-muted">
        The AI analysis is advice. This is the part that counts.
      </p>
      {buttons}
    </Card>
  );
}
