import { Check, CircleHelp, Clock, Minus, type LucideIcon } from 'lucide-react';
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
      <p className="mb-5 text-[13px] leading-[1.7] text-ink-body">{screening.reason}</p>

      <RequirementList
        icon={Check}
        title="Matched"
        subtitle="Found in the CV, with the words it was found in."
        items={screening.matchedRequirements}
        tone="text-pass"
      />
      <RequirementList
        icon={Minus}
        title="Missing"
        subtitle="Not in the CV. A preferred one is a note, not a refusal."
        items={screening.missingRequirements}
        tone="text-reject"
      />
      <RequirementList
        icon={CircleHelp}
        title="Could not tell"
        subtitle="The CV does not say enough either way — which is not the same as missing."
        items={screening.uncertainRequirements}
        tone="text-review"
      />
    </Card>
  );
}

interface RequirementListProps {
  icon: LucideIcon;
  title: string;
  subtitle: string;
  items: ScreenedRequirement[];
  tone: string;
}

function RequirementList({ icon: Icon, title, subtitle, items, tone }: RequirementListProps) {
  // An empty list is left out rather than shown as "none": three headings with
  // nothing under two of them says less than one heading with something under
  // it, and a PASS with nothing missing is the ordinary case.
  if (items.length === 0) return null;

  return (
    <section className="mb-5 last:mb-0">
      <h3 className={cn('flex items-center gap-1.5 text-[12px] font-medium', tone)}>
        <Icon size={13} strokeWidth={2} /> {title}
      </h3>
      <p className="mt-0.5 text-[12px] text-ink-faint">{subtitle}</p>
      <ul className="mt-2 flex flex-col gap-1.5">
        {items.map((item) => (
          <li key={item.label} className="text-[13px] text-ink-body">
            {item.label}
            {item.evidence !== null && (
              // The CV's own words, marked as a quote rather than blended in:
              // this is the candidate's claim, not the product's finding.
              <q className="mt-0.5 block border-l-2 border-line pl-2 text-[12px] text-ink-muted">
                {item.evidence}
              </q>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
