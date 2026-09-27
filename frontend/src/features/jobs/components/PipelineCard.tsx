import { Check } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { ApplicationStats } from '@/types';

/**
 * How the opening's CVs are doing: the counts, and the funnel they make.
 *
 * **Counted by the API over the whole opening** (T20.1), and deliberately
 * unaffected by the filters below, these are what the filters are chosen
 * from, and a count that shrank as you narrowed would be the size of the page
 * already on screen.
 *
 * **The funnel stops at "passed".** The stats say nothing about the telephonic
 * round or the physical interview, and a step drawn with a number made up
 * from one page of rows would be a guess dressed as a count.
 *
 * Each count carries a dot as well as a colour: `pass` and `review` are a few
 * points of hue apart, and about one in twelve men cannot tell them apart.
 */
const METRICS: { label: string; of: keyof ApplicationStats; dot: string }[] = [
  { label: 'Total applicants', of: 'total', dot: 'bg-ink-subtle' },
  { label: 'Passed', of: 'passed', dot: 'bg-pass' },
  { label: 'Needs review', of: 'review', dot: 'bg-review' },
  { label: 'Rejected', of: 'rejected', dot: 'bg-reject' },
];

export function PipelineCard({
  stats,
  className,
}: {
  stats: ApplicationStats | null;
  className?: string;
}) {
  const screened = stats ? stats.total - stats.pending : null;
  const steps = [
    { label: 'Applicants', value: stats?.total ?? null },
    { label: 'AI screened', value: screened },
    { label: 'Passed', value: stats?.passed ?? null },
  ];

  return (
    <Card className={cn('flex flex-col overflow-hidden', className)}>
      <dl className="grid grid-cols-2 sm:grid-cols-4">
        {METRICS.map(({ label, of, dot }, index) => (
          <div
            key={of}
            className={cn(
              'flex flex-col-reverse gap-1 border-line-soft px-5 py-4',
              index > 0 && 'sm:border-l',
              index % 2 === 1 && 'max-sm:border-l',
              index > 1 && 'max-sm:border-t',
            )}
          >
            <dt className="flex items-center gap-1.5 text-[12px] text-ink-muted">
              <span aria-hidden className={cn('size-1.5 rounded-full', dot)} />
              {label}
            </dt>
            <dd className="text-[22px] leading-none font-semibold tracking-[-0.5px] text-ink tabular-nums">
              {/* An em dash until the first answer: a zero would be a number
                  somebody could act on, and a made-up one. */}
              {stats === null ? <span className="text-ink-faint">-</span> : stats[of]}
            </dd>
          </div>
        ))}
      </dl>

      {/* Not on a phone: it repeats the counts just above it, and on a narrow
          screen it was a second box of the same numbers before the list. */}
      <ol
        aria-label="Screening funnel"
        className="flex flex-1 items-center border-t border-line-soft bg-surface-muted px-5 py-5 max-sm:hidden sm:px-8"
      >
        {steps.map((step, index) => {
          const reached = step.value !== null && step.value > 0;
          return (
            <li key={step.label} className={cn('flex items-start', index > 0 && 'flex-1')}>
              {index > 0 && (
                <span
                  aria-hidden
                  className={cn(
                    'mx-2 mt-3 h-0.5 flex-1 self-start rounded-full',
                    reached ? 'bg-primary-line' : 'bg-line',
                  )}
                />
              )}
              <div className="flex flex-col items-center text-center">
                <span
                  aria-hidden
                  className={cn(
                    'flex size-6 items-center justify-center rounded-full',
                    reached ? 'bg-primary text-white' : 'border border-line-strong bg-surface',
                  )}
                >
                  {reached && <Check size={13} strokeWidth={2.75} />}
                </span>
                <span className="mt-1.5 text-[15px] leading-none font-semibold text-ink tabular-nums">
                  {step.value ?? '-'}
                </span>
                <span className="mt-1 text-[11.5px] whitespace-nowrap text-ink-muted">
                  {step.label}
                </span>
              </div>
            </li>
          );
        })}
      </ol>

      {stats !== null && stats.pending > 0 && (
        <p className="border-t border-line-soft px-5 py-2.5 text-[12px] text-ink-muted">
          <span className="font-medium text-ink tabular-nums">{stats.pending}</span> waiting for the
          AI analysis, or could not be read.
        </p>
      )}
    </Card>
  );
}
