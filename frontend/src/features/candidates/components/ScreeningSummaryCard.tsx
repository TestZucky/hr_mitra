import { Check, CircleHelp, Clock, X, type LucideIcon } from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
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

/** Reads as the HR's own sentence about the verdict, not as a label. */
const VERDICT: Record<Screening['decision'], string> = {
  PASS: 'Meets what this opening asks for.',
  REJECT: 'Does not meet a requirement this opening treats as mandatory.',
  REVIEW: 'Needs a person to decide.',
};

export function ScreeningSummaryCard({ screening }: { screening: Screening | null }) {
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
      <div className="mb-4 flex flex-wrap items-center gap-x-2.5 gap-y-1">
        <h2 className="text-[13px] font-medium text-ink">CV screening</h2>
        <Badge status={screening.decision} />
        <span className="text-[12px] text-ink-muted">{VERDICT[screening.decision]}</span>
      </div>

      {/* The reason first. It is the one part that is always written, and on a
          REJECT or a REVIEW it is often the only part that says anything — a
          candidate can be rejected on one requirement with nothing matched. */}
      <p className="mb-5 rounded-control border border-line-soft bg-surface-muted px-3.5 py-3 text-[13px] leading-[1.7] text-ink-body">
        {screening.reason}
      </p>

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

/** What each mark means and looks like. The note is what a line says when the
 * CV gives it nothing to quote — a bare label under "Not met" does not say
 * whether the CV lacked the thing or merely lacked the detail. */
const MARKS: Record<Mark, { icon: LucideIcon; tone: string; note: string | null }> = {
  matched: { icon: Check, tone: 'text-pass', note: null },
  missing: { icon: X, tone: 'text-reject', note: 'Not in the CV.' },
  unsettled: { icon: CircleHelp, tone: 'text-review', note: 'The CV does not say either way.' },
};

interface ColumnProps {
  title: string;
  count: number;
  tone: string;
  empty: string;
  findings: Finding[];
}

function Column({ title, count, tone, empty, findings }: ColumnProps) {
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

      {findings.length === 0 ? (
        <p className="text-[12.5px] leading-[1.6] text-ink-faint">{empty}</p>
      ) : (
        <ul className="flex flex-col gap-2.5">
          {findings.map(({ item, mark }) => {
            const { icon: Icon, tone: markTone, note } = MARKS[mark];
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
                <div className="min-w-0">
                  <span className="text-[13px] leading-[1.5] text-ink">{item.label}</span>
                  {item.evidence !== null ? (
                    // The CV's own words, marked as a quote rather than blended
                    // in: this is the candidate's claim, not our finding.
                    <q className="mt-0.5 block border-l-2 border-line pl-2 text-[12px] leading-[1.55] text-ink-muted">
                      {item.evidence}
                    </q>
                  ) : (
                    note && <p className="mt-0.5 text-[12px] text-ink-subtle">{note}</p>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
