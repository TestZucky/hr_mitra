import { ArrowRight, ClipboardCheck, Link2Off, Loader, MailX, Phone, PhoneOff } from 'lucide-react';
import { useState } from 'react';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { ConfirmDialog } from '@/components/ui/ConfirmDialog';
import { cn } from '@/lib/cn';
import { ApiError, ErrorCode } from '@/lib/api';
import { PaidPlanLink } from '@/features/plan/PaidPlanLink';
import { usedUp } from '@/features/plan/useFreePlan';
import type { ApplicationDetail, HrVerdict, Allowance } from '@/types';
import { decide } from '../api';
import { nextSteps, type Choice } from '../nextSteps';

/**
 * The next step for a candidate, and only where there is one to take (D23).
 *
 * | Where they are | What is offered |
 * | --- | --- |
 * | AI analysis done, **REVIEW** | Move to telephonic round · Reject |
 * | AI analysis done, **REJECT** | Move to telephonic round anyway |
 * | **Telephonic round** | Shortlist · Reject |
 * | **Rejected by the AI interview** | Shortlist anyway |
 * | anything else | nothing |
 *
 * A PASS has already moved on to the telephonic round by itself, and
 * shortlisted and the HR's own rejection are where the product stops. A step
 * against the AI's rejection is an override (2026-09-29) and asks first. The
 * API enforces the same steps (409 `NOT_A_NEXT_STEP` / `AI_REJECTED`); this
 * only declines to offer what it would refuse.
 *
 * **Every decision carries the copy it was made from.** The same HR may have
 * this candidate open in two tabs, or on a laptop and a phone, and a
 * screening can land while the page sits open. Sending the `updatedAt` they
 * were looking at is what makes the second decision a **409 they are told
 * about** rather than one that silently overwrites the first (T19.2). When
 * that happens the page takes the server's sentence as written and reloads
 * underneath it.
 *
 * **The free plan's AI phone screens are counted beside the move into the
 * telephonic round**, and once they are used up the move asks first: the
 * candidate still gets there, with no AI call, and the HR has to call them.
 * Saying so before the click, not after, is what makes it a choice and a
 * reason to ask about a paid plan, rather than a link that silently never went.
 *
 * **`bare` drops the card and the heading**: it sits in the candidate's own
 * name area, under the badge that says where they are.
 */

interface DecisionPanelProps {
  application: ApplicationDetail;
  className?: string;
  /** Just the buttons: no card, no heading. */
  bare?: boolean;
  /** The AI interview has no result yet: the step out of the telephonic round
   * waits for it (the API refuses it too, `INTERVIEW_PENDING`). */
  awaitingInterview?: boolean;
  /** The candidate holds an interview link nobody has started a call on.
   * Deciding cancels it, so the step out of the round asks first. */
  unusedLink?: boolean;
  /** The latest AI interview was scored FAIL: the HR may shortlist anyway. */
  interviewFailed?: boolean;
  /** The free plan's AI phone screens, null until known. */
  interviewAllowance?: Allowance | null;
  /** The application as it stands after a decision, the server sends the whole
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
  unusedLink = false,
  interviewFailed = false,
  interviewAllowance = null,
}: DecisionPanelProps) {
  // Which verdict is in flight, so only the button that was pressed spins.
  const [deciding, setDeciding] = useState<HrVerdict | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmingNoCall, setConfirmingNoCall] = useState(false);
  const [cancellingLink, setCancellingLink] = useState<HrVerdict | null>(null);
  const [overriding, setOverriding] = useState<Choice | null>(null);
  const cancelsLink = unusedLink && application.status === 'TELEPHONIC_ROUND';

  const choices = nextSteps(application, interviewFailed);
  const offersTheRound = choices.some((choice) => choice.verdict === 'TELEPHONIC_ROUND');
  const callsUsedUp = usedUp(interviewAllowance);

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
              onClick={() => {
                if (choice.overrides) setOverriding(choice);
                else if (choice.verdict === 'TELEPHONIC_ROUND' && callsUsedUp)
                  setConfirmingNoCall(true);
                else if (cancelsLink) setCancellingLink(choice.verdict);
                else choose(choice.verdict);
              }}
              // Both, so a second click cannot race the first, and the token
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

      {offersTheRound && interviewAllowance !== null && (
        <p className={cn('mt-2 text-[12px] text-ink-muted', bare && 'text-right')}>
          {callsUsedUp
            ? `All ${interviewAllowance.allowance} free AI phone screens used`
            : `${interviewAllowance.allowance - interviewAllowance.used} of ${interviewAllowance.allowance} free AI phone screens left`}
        </p>
      )}

      {offersTheRound && interviewAllowance !== null && (
        <ConfirmDialog
          open={confirmingNoCall}
          title="Free AI phone screens used up"
          confirmLabel="Move without an AI call"
          confirmVariant="primary"
          onCancel={() => setConfirmingNoCall(false)}
          onConfirm={() => {
            setConfirmingNoCall(false);
            choose('TELEPHONIC_ROUND');
          }}
          lead={`All ${interviewAllowance.allowance} free AI phone screens are sent.`}
          points={[
            {
              icon: ArrowRight,
              text: `${application.candidateName ?? 'This candidate'} moves to the telephonic round.`,
            },
            { icon: PhoneOff, text: 'No AI call link is sent.' },
            { icon: Phone, text: 'Call them yourself.' },
          ]}
        >
          Want more? <PaidPlanLink />.
        </ConfirmDialog>
      )}

      <ConfirmDialog
        open={overriding !== null}
        title="Overrule the AI?"
        confirmLabel={overriding?.label ?? ''}
        confirmVariant="primary"
        onCancel={() => setOverriding(null)}
        onConfirm={() => {
          if (overriding !== null) choose(overriding.verdict);
          setOverriding(null);
        }}
        lead={overriding?.overrides}
        points={[
          {
            icon: ArrowRight,
            text:
              overriding?.verdict === 'SHORTLISTED'
                ? `${application.candidateName ?? 'This candidate'} is shortlisted.`
                : `${application.candidateName ?? 'This candidate'} moves to the telephonic round and gets an AI interview link.`,
          },
          { icon: ClipboardCheck, text: 'Recorded as your decision, shown on the candidate.' },
        ]}
      />

      {cancelsLink && (
        <ConfirmDialog
          open={cancellingLink !== null}
          title="Cancel the AI interview link?"
          confirmLabel={cancellingLink === 'REJECTED' ? 'Reject anyway' : 'Shortlist anyway'}
          confirmVariant={cancellingLink === 'REJECTED' ? 'danger' : 'primary'}
          onCancel={() => setCancellingLink(null)}
          onConfirm={() => {
            if (cancellingLink !== null) choose(cancellingLink);
            setCancellingLink(null);
          }}
          lead={`${application.candidateName ?? 'This candidate'} has not used it yet.`}
          points={[
            { icon: Link2Off, text: 'Deciding now cancels the link.' },
            { icon: MailX, text: 'They are not emailed; the link says it is no longer needed.' },
          ]}
        />
      )}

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
