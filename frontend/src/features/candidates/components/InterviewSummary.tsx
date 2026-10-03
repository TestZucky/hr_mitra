import { CircleAlert } from 'lucide-react';
import type { Interview } from '@/types';
import { cn } from '@/lib/cn';
import { callScore, RESULT } from '../interviewResult';

const METER: Record<NonNullable<Interview['result']>, string> = {
  PASS: 'bg-pass',
  UNSURE: 'bg-review',
  FAIL: 'bg-reject',
};

// The app's note on the score against the opening's bar, which leads with
// the score the meter already shows: "Score 62/100; this opening's ...".
const SCORE_NOTE = /^Score \d+\/100;\s*/;

/**
 * A scored call at a glance (2026-10-03): the verdict and score, the app's
 * own notes as key points (off topic, salary, notice), and the model's
 * account. Shared by the overview's card, which links on to the detailed
 * report, and the top of that report. `compact` clamps the account.
 *
 * A call scored before the notes were kept apart has none, and its whole
 * summary is the account.
 */
export function InterviewSummary({
  interview,
  compact = false,
}: {
  interview: Interview;
  compact?: boolean;
}) {
  const total = callScore(interview);
  const result = interview.result;
  const notes = interview.notes ?? [];
  const barNote = notes.find((note) => SCORE_NOTE.test(note));
  const keyPoints = notes.filter((note) => note !== barNote);
  const account = interview.narrative ?? interview.summary;

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3">
        {result && (
          <span
            className={cn(
              'rounded-full border px-2.5 py-0.5 text-[12px] font-medium',
              RESULT[result].tone,
            )}
          >
            {RESULT[result].label}
          </span>
        )}
        {total !== null && (
          <p
            className="leading-none text-ink tabular-nums"
            aria-label={`Score ${total} out of 100`}
          >
            <span className="text-[24px] font-semibold tracking-[-0.5px]">{total}</span>
            <span className="text-[13px] text-ink-muted">/100</span>
          </p>
        )}
      </div>

      {total !== null && (
        <div className="mt-2.5 h-1.5 overflow-hidden rounded-full bg-surface-muted" aria-hidden>
          <div
            className={cn('h-full rounded-full', result ? METER[result] : 'bg-primary')}
            style={{ width: `${Math.max(0, Math.min(100, total))}%` }}
          />
        </div>
      )}
      {barNote && (
        <p className="mt-1.5 text-[12px] text-ink-subtle">
          {capitalise(barNote.replace(SCORE_NOTE, ''))}
        </p>
      )}

      {keyPoints.length > 0 && (
        <ul className="mt-4 flex flex-col gap-1.5">
          {keyPoints.map((note) => (
            <li
              key={note}
              className="flex items-start gap-2 text-[12.5px] leading-[1.5] text-ink-body"
            >
              <CircleAlert
                size={13}
                strokeWidth={2}
                aria-hidden
                className="mt-[3px] shrink-0 text-ink-subtle"
              />
              <span>{note}</span>
            </li>
          ))}
        </ul>
      )}

      {account && (
        <div className="mt-4 rounded-control bg-surface-muted px-3.5 py-3">
          <h3 className="text-[12px] font-semibold text-ink">Summary</h3>
          <p
            className={cn(
              'mt-1 text-[13px] leading-[1.6] text-ink-body',
              compact && 'line-clamp-5',
            )}
          >
            {account}
          </p>
        </div>
      )}
    </div>
  );
}

function capitalise(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
