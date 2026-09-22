import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { ApplicationSummary, ScreeningDecision } from '@/types';

/**
 * How the opening's CVs are doing, counted from the list itself.
 *
 * Counted here rather than asked for, because the list is already loaded and a
 * second endpoint answering "how many passed" would be a second thing that can
 * disagree with what is on the screen underneath it.
 *
 * "Pending" is every CV without a decision — waiting, being screened, or one
 * that could not be read. They are one number because the question the tile
 * answers is "how many do I not have an answer for", and the rows below say
 * which is which.
 */

const DECISIONS: { label: string; decision: ScreeningDecision; tone: string }[] = [
  { label: 'Pass', decision: 'PASS', tone: 'text-pass' },
  { label: 'Review', decision: 'REVIEW', tone: 'text-review' },
  { label: 'Reject', decision: 'REJECT', tone: 'text-reject' },
];

export function JobStats({ applications }: { applications: ApplicationSummary[] }) {
  const stats = [
    { label: 'Total', count: applications.length, tone: 'text-ink-muted' },
    ...DECISIONS.map(({ label, decision, tone }) => ({
      label,
      tone,
      count: applications.filter((application) => application.decision === decision).length,
    })),
    {
      label: 'Pending',
      tone: 'text-ink-subtle',
      count: applications.filter((application) => application.decision === null).length,
    },
  ];

  return (
    <div className="mb-6 grid grid-cols-3 gap-3 sm:flex">
      {stats.map((stat) => (
        <Card key={stat.label} className="min-w-[90px] px-[18px] py-3">
          <div
            className={cn('text-[20px] font-semibold tracking-[-0.5px] tabular-nums', stat.tone)}
          >
            {stat.count}
          </div>
          <div className="mt-0.5 text-[12px] text-ink-muted">{stat.label}</div>
        </Card>
      ))}
    </div>
  );
}
