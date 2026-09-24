import { Check, Loader, X, type LucideIcon } from 'lucide-react';
import { useState } from 'react';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import { ApiError, ErrorCode } from '@/lib/api';
import type { ApplicationDetail, HrVerdict } from '@/types';
import { decide } from '../api';

/**
 * The two decisions an HR makes about a candidate.
 *
 * **Two, not three.** The engine answers PASS, REJECT or REVIEW because the
 * honest answer to a thin CV is neither yes nor no (T17); a person has no such
 * problem. Moving on and not moving on is the whole of what this does, and a
 * candidate nobody has decided about yet is simply one with no verdict.
 *
 * **Every decision carries the copy it was made from.** The same HR may have
 * this candidate open in two tabs, or on a laptop and a phone — and a
 * screening can land while the page sits open. Sending the `updatedAt` they
 * were looking at is what makes the second decision a **409 they are told
 * about** rather than one that silently overwrites the first (T19.2).
 *
 * When that happens the page takes the server's sentence as written and
 * reloads underneath it, so the buttons are immediately usable again against
 * where the candidate now actually is — being told you were out of date is
 * only useful if you are then shown what is true.
 *
 * **Not while the CV is still being screened** — the page does not show these
 * buttons then, and the API refuses a decision with a 409: until the worker has
 * read the CV there is nothing on the page to decide from.
 *
 * **`bare` drops the card and the heading.** It sits in the candidate's own
 * name area now rather than in a panel of its own: "Your decision" over two
 * buttons beside the verdict badge is a title for something that is already
 * obvious, and the badge above the buttons says what the decision currently
 * is better than a sentence under them did.
 */

interface Choice {
  verdict: HrVerdict;
  label: string;
  /** What the panel says once this is the verdict that stands. */
  done: string;
  icon: LucideIcon;
  /** How the button that is *not* the current verdict looks: moving somebody
   * on is the action this page is for, so it leads. */
  variant: 'primary' | 'ghost';
  /** And how it looks once it **is** the verdict. Spelled out per choice
   * rather than reusing one "selected" style, because a green tick on a
   * rejection reads as approval of the wrong thing. */
  chosen: string;
}

const CHOICES: Choice[] = [
  {
    verdict: 'SHORTLISTED',
    label: 'Move to Interview',
    done: 'Moved to interview',
    icon: Check,
    variant: 'primary',
    chosen: 'border border-pass-line bg-pass-tint text-pass',
  },
  {
    verdict: 'REJECTED',
    label: 'Reject',
    done: 'Rejected',
    icon: X,
    variant: 'ghost',
    chosen: 'border border-reject-line bg-reject-tint text-reject',
  },
];

interface DecisionPanelProps {
  application: ApplicationDetail;
  className?: string;
  /** Just the buttons: no card, no heading. */
  bare?: boolean;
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
}: DecisionPanelProps) {
  // Which verdict is in flight, so only the button that was pressed spins.
  const [deciding, setDeciding] = useState<HrVerdict | null>(null);
  const [error, setError] = useState<string | null>(null);

  const current = CHOICES.find((choice) => choice.verdict === application.status);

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
        {CHOICES.map((choice) => {
          const stands = application.status === choice.verdict;
          const Icon = choice.icon;
          return (
            <button
              key={choice.verdict}
              type="button"
              className={cn(
                buttonStyles({ variant: choice.variant }),
                'font-medium',
                stands && choice.chosen,
              )}
              onClick={() => choose(choice.verdict)}
              // Both, so a second click cannot race the first — and the token
              // the first one sent is stale the moment it lands.
              disabled={deciding !== null}
              aria-pressed={stands}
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

  if (bare) return <div className={className}>{buttons}</div>;

  return (
    <Card className={cn('mb-4 p-4 sm:p-5', className)}>
      <h2 className="text-[13px] font-medium text-ink">Your decision</h2>
      <p className="mt-0.5 mb-3 text-[12px] text-ink-muted">
        {current
          ? `${current.done}. You can change this.`
          : 'The screening is advice. This is the part that counts.'}
      </p>
      {buttons}
    </Card>
  );
}
