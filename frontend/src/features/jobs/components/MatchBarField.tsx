import { useId } from 'react';
import { cn } from '@/lib/cn';

/**
 * How closely candidates must match to meet an opening's bar (T39.2, D17).
 *
 * A slider in steps of five, because nobody's bar is 63 rather than 65, with
 * the number written large beside it. The two notes are the point: the HR is
 * asked to be honest rather than aspirational, a bar of 90 leaves most of a
 * real pile below it, and told it is not a commitment, since changing it
 * later only changes which candidates the list shows.
 */

/** What a bar of that height is like, so the number means something. */
function feel(percent: number): string {
  if (percent >= 85) return 'Very strict: only close matches meet it.';
  if (percent >= 70) return 'Strict: most requirements must be shown.';
  if (percent >= 50) return 'Balanced: the essentials, with some gaps allowed.';
  return 'Lenient: anyone showing part of what you ask for.';
}

/** The average mark out of 10 an AI phone screen needs to pass at this bar:
 * 4 + bar / 20, as the server marks it. */
function callPassMark(percent: number): string {
  // Up to two places, as the bar moves in fives: 7, 7.25, 7.5, never rounded
  // to a mark that is not the one.
  return String(4 + percent / 20);
}

interface MatchBarFieldProps {
  value: number;
  onChange: (value: number) => void;
  /** Leave out the "don't worry" line where the change is being made now. */
  showEditableNote?: boolean;
  className?: string;
}

export function MatchBarField({
  value,
  onChange,
  showEditableNote = true,
  className,
}: MatchBarFieldProps) {
  const id = useId();

  return (
    <div className={className}>
      <p className="text-[13px] leading-[1.6] text-ink-muted">
        <strong className="font-medium text-ink">Be honest here.</strong> The stricter you are, the
        fewer candidates will meet it. A very high bar can leave good people just below it.
      </p>

      <div className="mt-4 flex items-center gap-4">
        <input
          id={id}
          type="range"
          min={0}
          max={100}
          step={5}
          value={value}
          onChange={(event) => onChange(Number(event.target.value))}
          aria-label="Minimum match"
          aria-valuetext={`${value}%`}
          className="h-2 min-w-0 flex-1 cursor-pointer accent-primary"
        />
        <output
          htmlFor={id}
          className="w-[4.5rem] shrink-0 text-right text-[22px] font-semibold tracking-[-0.4px] text-ink tabular-nums"
        >
          {value}%
        </output>
      </div>
      <p className={cn('mt-1.5 text-[12px] text-ink-subtle')}>{feel(value)}</p>
      {/* The server's rule (`assessment.cutoffs`), 2026-10-01: the bar sets how
          strictly the AI phone screen is marked too. */}
      <p className="mt-1 text-[12px] text-ink-subtle">
        AI phone screens pass at an average of {callPassMark(value)} out of 10 or more.
      </p>

      {showEditableNote && (
        <p className="mt-3 text-[12px] leading-[1.6] text-ink-subtle">
          Don&apos;t worry, you can change this later. It only filters your candidate list; nobody
          is screened again.
        </p>
      )}
    </div>
  );
}
