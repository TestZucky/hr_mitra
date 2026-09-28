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
 * **The funnel runs to the shortlist**: CVs, AI passed, sent the AI call, took
 * it, shortlisted. Under each step, in small type, whoever stopped short of
 * it, so an HR can see where candidates are lost and where they are waiting.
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

/** The non-zero parts, one line each. */
function stopped(parts: [number, string][]): string[] {
  return parts.filter(([count]) => count > 0).map(([count, what]) => `${count} ${what}`);
}

const STEPS = ['CVs', 'AI passed', 'Sent AI call', 'Took the call', 'Shortlisted'];

/** Each step's count, and under it whoever stopped short of it. */
function funnelOf(stats: ApplicationStats | null) {
  if (stats === null) return STEPS.map((label) => ({ label, value: null, notes: [] }));
  const scoring = stats.attended - stats.callPassed - stats.callUnsure - stats.callFailed;
  const counts = [stats.total, stats.passed, stats.invited, stats.attended, stats.shortlisted];
  const notes = [
    [],
    stopped([
      [stats.rejected, 'rejected'],
      [stats.review, 'to review'],
    ]),
    [],
    stopped([
      [stats.waiting, 'yet to call'],
      [stats.notAttended, 'did not attend'],
    ]),
    stopped([
      [stats.callFailed, 'failed the call'],
      [stats.callUnsure, 'to decide'],
      [scoring, 'being scored'],
    ]),
  ];
  return STEPS.map((label, index) => ({ label, value: counts[index], notes: notes[index] }));
}

export function PipelineCard({
  stats,
  className,
}: {
  stats: ApplicationStats | null;
  className?: string;
}) {
  const steps = funnelOf(stats);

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

      {/* Across the card only on a wide screen: below that the card is a
          column beside the upload, too narrow for five steps and their notes,
          so they run down it. */}
      <ol
        aria-label="Candidate funnel"
        className="flex flex-1 flex-col gap-3 border-t border-line-soft bg-surface-muted px-5 py-5 xl:flex-row xl:items-start xl:gap-0 xl:px-6"
      >
        {steps.map((step, index) => {
          const reached = step.value !== null && step.value > 0;
          return (
            <li
              key={step.label}
              className={cn('flex items-start', index > 0 && 'xl:min-w-0 xl:flex-1')}
            >
              {index > 0 && (
                <span
                  aria-hidden
                  className={cn(
                    'mx-2 mt-3 h-0.5 min-w-3 flex-1 self-start rounded-full max-xl:hidden',
                    reached ? 'bg-primary-line' : 'bg-line',
                  )}
                />
              )}
              <div className="flex items-start gap-3 xl:w-[96px] xl:shrink-0 xl:flex-col xl:items-center xl:gap-0 xl:text-center">
                <span
                  aria-hidden
                  className={cn(
                    'flex size-6 shrink-0 items-center justify-center rounded-full',
                    reached ? 'bg-primary text-white' : 'border border-line-strong bg-surface',
                  )}
                >
                  {reached && <Check size={13} strokeWidth={2.75} />}
                </span>
                <div className="flex flex-col max-xl:pt-0.5 xl:items-center">
                  <span className="text-[15px] leading-none font-semibold text-ink tabular-nums xl:mt-1.5">
                    {step.value ?? '-'}
                  </span>
                  <span className="mt-1 text-[11.5px] whitespace-nowrap text-ink-muted">
                    {step.label}
                  </span>
                  {step.notes.map((note, line) => (
                    <span
                      key={note}
                      className={cn(
                        'text-[11px] leading-[1.35] whitespace-nowrap text-ink-muted',
                        line === 0 ? 'mt-1' : 'mt-0.5',
                      )}
                    >
                      {note}
                    </span>
                  ))}
                </div>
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
