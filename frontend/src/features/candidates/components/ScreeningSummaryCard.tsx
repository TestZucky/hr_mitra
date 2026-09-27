import { Check, CircleHelp, Clock, X, type LucideIcon } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { Revealable } from '@/components/ui/Revealable';
import { ReportButton } from '@/features/feedback/ReportButton';
import { cn } from '@/lib/cn';
import type { ScreenedRequirement, Screening } from '@/types';

/**
 * What the engine decided about one CV, in the TDD's shape.
 *
 * **The headline score is gone, and so are "key strengths" and "points of
 * concern".** The TDD says so in as many words: `AI Score: 87%` is not useful.
 * A percentage is a summary of a judgement nobody can check, and a bulleted
 * strength is the model's opinion with nothing behind it. What an HR can act on
 * is which of *their own* requirements were met, which were not, which could
 * not be settled from the CV, and a sentence saying why.
 *
 * **Three lists, not two.** Missing and uncertain look similar and are not:
 * missing is "the CV does not have this", uncertain is "the CV does not say
 * enough to tell". Collapsing them would let a thin CV read as a failing one,
 * which is the mistake this product must not make (T17).
 *
 * **A matched item shows the quote it was matched on.** Without evidence an
 * item is uncertain, never matched (T17.2), so a tick with nothing behind it
 * would be the one thing this card is not allowed to show.
 *
 * **Two columns, met and not met.** Three stacked lists made the answer to
 * "how did they do" something you had to assemble by scrolling; side by side
 * it is one glance. The distinction the three lists existed to protect is
 * kept **inside** the right-hand column rather than thrown away: a missing
 * requirement carries a cross, an unsettled one a question mark and the line
 * that says the CV did not have enough to tell. Collapsing those two into one
 * cross is exactly how a thin CV comes to read as a failing one (T17).
 *
 * Every finding is one bullet, and the mark is the bullet: the requirement,
 * then the CV's own words under it. What an HR does with this page is scan it.
 */

export function ScreeningSummaryCard({
  screening,
  applicationId,
}: {
  screening: Screening | null;
  /** Offers a report on the screening when given. */
  applicationId?: string;
}) {
  if (screening === null) {
    return (
      <Card className="mb-4 p-8 text-center">
        <Clock size={24} strokeWidth={1.5} className="mx-auto mb-2 text-ink-faint" />
        <div className="text-[13px] font-medium text-ink-muted">Screening in progress</div>
        <div className="mt-1 text-[12px] text-ink-subtle">
          The CV is being read and checked against this opening.
        </div>
      </Card>
    );
  }

  // Missing and unsettled share a column because the HR's question is "what is
  // not settled", and they keep their own mark inside it because the answer to
  // "why not" is different for each.
  const notMet: Finding[] = [
    ...screening.missingRequirements.map((item) => ({ item, mark: 'missing' as const })),
    ...screening.uncertainRequirements.map((item) => ({ item, mark: 'unsettled' as const })),
  ];

  return (
    <Card className="mb-4 p-4 sm:p-6">
      {/* **No header, no reason** (T39.5). The verdict is the badge beside the
          candidate's name, and the two columns below are the reason, item by
          item, a sentence restating them was a third copy of the same answer.
          The heading stays for a screen reader, which navigates by them. */}
      <h2 className="sr-only">Requirements</h2>
      {applicationId && (
        <div className="-mt-2 mb-2 flex justify-end">
          <ReportButton topic="CV_SCREENING" subjectId={applicationId} />
        </div>
      )}
      <div className="grid gap-5 sm:grid-cols-2 sm:gap-6">
        <Column
          title="Met"
          count={screening.matchedRequirements.length}
          tone="border-pass-line"
          empty="Nothing this opening asks for was found in the CV."
          findings={screening.matchedRequirements.map((item) => ({ item, mark: 'matched' }))}
        />
        <Column
          title="Not met"
          count={notMet.length}
          tone="border-reject-line"
          empty="Everything this opening asks for was found."
          findings={notMet}
          legend
        />
      </div>
    </Card>
  );
}

type Mark = 'matched' | 'missing' | 'unsettled';

interface Finding {
  item: ScreenedRequirement;
  mark: Mark;
}

/** What each mark means and looks like. `said` is the mark in words, for a
 * screen reader: the icon is decoration to one, and "missing" against "the CV
 * does not say" is the whole difference between the two (T17). */
const MARKS: Record<Mark, { icon: LucideIcon; tone: string; said: string }> = {
  matched: { icon: Check, tone: 'text-pass', said: 'Found' },
  missing: { icon: X, tone: 'text-reject', said: 'Not in the CV' },
  unsettled: { icon: CircleHelp, tone: 'text-review', said: 'The CV does not say' },
};

interface ColumnProps {
  title: string;
  count: number;
  tone: string;
  empty: string;
  findings: Finding[];
  /** Say once, under the heading, what the two marks mean, instead of a
   * note under every item that repeated it. */
  legend?: boolean;
}

function Column({ title, count, tone, empty, findings, legend = false }: ColumnProps) {
  return (
    <section className="min-w-0">
      <h3
        className={cn(
          'mb-2.5 flex items-baseline gap-1.5 border-b-2 pb-1.5 text-[12px] font-semibold tracking-[0.3px] text-ink uppercase',
          tone,
        )}
      >
        {title}
        <span className="text-[11px] font-medium text-ink-faint tabular-nums">{count}</span>
      </h3>
      {legend && findings.length > 0 && (
        <p aria-hidden className="-mt-1 mb-2.5 flex flex-wrap gap-x-3 text-[11px] text-ink-subtle">
          <span className="inline-flex items-center gap-1">
            <X size={11} strokeWidth={2.5} className="text-reject" /> not in the CV
          </span>
          <span className="inline-flex items-center gap-1">
            <CircleHelp size={11} strokeWidth={2.5} className="text-review" /> the CV doesn&apos;t
            say
          </span>
        </p>
      )}

      {findings.length === 0 ? (
        <p className="text-[12.5px] leading-[1.6] text-ink-faint">{empty}</p>
      ) : (
        <ul className="flex flex-col gap-2.5">
          {findings.map(({ item, mark }) => {
            const { icon: Icon, tone: markTone, said } = MARKS[mark];
            return (
              <li key={`${mark}-${item.label}`} className="flex items-start gap-2">
                {/* The mark is the bullet. A disc plus a tick is two bullets
                    for one point, and the shape is what tells a missing
                    requirement from one the CV simply did not settle. */}
                <Icon
                  size={13}
                  strokeWidth={2.5}
                  aria-hidden
                  className={cn('mt-[3px] shrink-0', markTone)}
                />
                {/* The CV's own words behind the arrow (T39.5): the candidate's
                    claim, one click away rather than always open. */}
                <Revealable
                  className="min-w-0"
                  detail={item.evidence}
                  label={
                    <span className="text-[13px] leading-[1.5] text-ink">
                      <span className="sr-only">{said}: </span>
                      {item.label}
                    </span>
                  }
                />
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
