import { CircleCheck, CircleHelp, CircleX, TriangleAlert } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { ReportButton } from '@/features/feedback/ReportButton';
import { cn } from '@/lib/cn';
import type { Screening, ScreeningDecision } from '@/types';
import { ScoreBreakdownList } from './ScoreBreakdownList';

/**
 * The AI analysis in one card: the verdict, the requirements the CV met, and
 * the ones somebody should check on a call.
 *
 * **A digest, not the findings.** The CV screening tab has every requirement
 * with the CV's own words behind it; this is the top of each list, so the
 * overview answers "how did they do" at a glance and the tab answers "show
 * me". Missing and unsettled stay told apart by their mark (T17): a thin CV
 * must never read as a failing one.
 */
const VERDICT: Record<
  ScreeningDecision,
  { label: string; tone: string; icon: typeof CircleCheck }
> = {
  PASS: { label: 'Pass', tone: 'border-pass-line bg-pass-tint text-pass', icon: CircleCheck },
  REVIEW: {
    label: 'Needs your review',
    tone: 'border-review-line bg-review-tint text-review',
    icon: TriangleAlert,
  },
  REJECT: { label: 'Reject', tone: 'border-reject-line bg-reject-tint text-reject', icon: CircleX },
};

/** How many of each list the digest shows before pointing at the tab. */
const SHOWN = 5;

export function RecommendationCard({
  applicationId,
  screening,
  onSeeAll,
  className,
}: {
  applicationId: string;
  screening: Screening;
  /** Open the CV screening tab. */
  onSeeAll: () => void;
  className?: string;
}) {
  const verdict = VERDICT[screening.decision];
  const Icon = verdict.icon;
  const toVerify = [
    ...screening.missingRequirements.map((item) => ({ item, missing: true })),
    ...screening.uncertainRequirements.map((item) => ({ item, missing: false })),
  ];
  const hidden =
    Math.max(0, screening.matchedRequirements.length - SHOWN) +
    Math.max(0, toVerify.length - SHOWN);

  return (
    <Card className={cn('p-4 sm:p-5', className)}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-[13.5px] font-semibold text-ink">AI recommendation</h2>
        <ReportButton topic="CV_SCREENING" subjectId={applicationId} className="-my-1" />
      </div>

      {/* **No reason sentence** (T39.5): the two lists below are the reason,
          item by item, and a sentence restating them was a second copy. */}
      <div className={cn('rounded-control border px-3.5 py-3', verdict.tone)}>
        <div className="flex items-center justify-between gap-3">
          <span className="flex items-center gap-2 text-[15px] font-semibold">
            <Icon size={17} strokeWidth={2} aria-hidden /> {verdict.label}
          </span>
          {screening.matchPercent !== null && (
            <span className="text-[13px] font-medium tabular-nums">
              {screening.matchPercent}% match
            </span>
          )}
        </div>
      </div>

      {screening.scoreBreakdown && <ScoreBreakdownList breakdown={screening.scoreBreakdown} />}

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <section>
          <h3 className="mb-2 text-[12px] font-semibold text-ink">Key strengths</h3>
          {screening.matchedRequirements.length === 0 ? (
            <p className="text-[12.5px] text-ink-subtle">None of the requirements were found.</p>
          ) : (
            <ul className="flex flex-col gap-1.5">
              {screening.matchedRequirements.slice(0, SHOWN).map((item) => (
                <li
                  key={item.label}
                  className="flex items-start gap-2 text-[12.5px] leading-[1.45] text-ink-body"
                >
                  <CircleCheck
                    size={14}
                    strokeWidth={2.25}
                    aria-hidden
                    className="mt-[1px] shrink-0 text-pass"
                  />
                  <span className="line-clamp-2">{item.label}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section>
          <h3 className="mb-2 text-[12px] font-semibold text-ink">Areas to verify</h3>
          {toVerify.length === 0 ? (
            <p className="text-[12.5px] text-ink-subtle">Everything asked for was found.</p>
          ) : (
            <ul className="flex flex-col gap-1.5">
              {toVerify.slice(0, SHOWN).map(({ item, missing }) => (
                <li
                  key={item.label}
                  className="flex items-start gap-2 text-[12.5px] leading-[1.45] text-ink-body"
                >
                  {missing ? (
                    <CircleX
                      size={14}
                      strokeWidth={2.25}
                      aria-hidden
                      className="mt-[1px] shrink-0 text-reject"
                    />
                  ) : (
                    <CircleHelp
                      size={14}
                      strokeWidth={2.25}
                      aria-hidden
                      className="mt-[1px] shrink-0 text-review"
                    />
                  )}
                  <span className="line-clamp-2">
                    <span className="sr-only">
                      {missing ? 'Not in the CV: ' : 'The CV does not say: '}
                    </span>
                    {item.label}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <button
        type="button"
        onClick={onSeeAll}
        className="mt-4 cursor-pointer text-[12.5px] font-medium text-primary hover:text-primary-hover"
      >
        {hidden > 0 ? `See all findings (${hidden} more)` : 'See the evidence'} →
      </button>
    </Card>
  );
}
