import { cn } from '@/lib/cn';
import type { HrVerdict, JobStatus, ScreeningStatus } from '@/types';

/** `ARCHIVED` is not a job status — it is `archivedAt` — but to the HR it is
 * one of an opening's five states, so it is shown as one (T36). */
type BadgeStatus = JobStatus | 'ARCHIVED' | ScreeningStatus | HrVerdict;

const TONES = {
  positive: 'border-pass-line bg-pass-tint text-pass',
  warning: 'border-review-line bg-review-tint text-review',
  negative: 'border-reject-line bg-reject-tint text-reject',
  neutral: 'border-line bg-surface-muted text-ink-muted',
} as const;

/** The dot, which is what makes the four tell apart without relying on the
 * tint — the difference between `pass-tint` and `review-tint` is a few points
 * of hue, and about one in twelve men cannot see it. */
const DOTS = {
  positive: 'bg-pass',
  warning: 'bg-review',
  negative: 'bg-reject',
  neutral: 'bg-ink-subtle',
} as const;

const STATUS_TONE: Record<BadgeStatus, keyof typeof TONES> = {
  PASS: 'positive',
  REVIEW: 'warning',
  REJECT: 'negative',
  Pending: 'neutral',
  DRAFT: 'neutral',
  OPEN: 'positive',
  HOLD: 'warning',
  CLOSED: 'negative',
  ARCHIVED: 'neutral',
  // The HR's verdict, which is not the engine's — `PASS` and `SHORTLISTED`
  // share a tone because they mean the same thing to whoever is reading, and
  // differ in who decided it.
  TELEPHONIC_ROUND: 'positive',
  SHORTLISTED: 'positive',
  REJECTED: 'negative',
};

/**
 * Only for the statuses the API shouts.
 *
 * The others are already written the way they are read — `Scheduled`, `PASS` —
 * and listing them here would mean two places to change a word. Anything
 * missing falls back to itself.
 */
const STATUS_LABEL: Partial<Record<BadgeStatus, string>> = {
  DRAFT: 'Draft',
  // Said as what the HR is doing, not as a database word (T36).
  OPEN: 'Actively recruiting',
  HOLD: 'Recruitment paused',
  CLOSED: 'Recruiting closed',
  ARCHIVED: 'Archived',
  TELEPHONIC_ROUND: 'Telephonic round',
  // The last step the product takes a candidate to (D22).
  SHORTLISTED: 'Physical interview',
  REJECTED: 'Rejected',
};

export function Badge({ status }: { status: BadgeStatus }) {
  const tone = STATUS_TONE[status];

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[12px] font-medium whitespace-nowrap',
        TONES[tone],
      )}
    >
      <span aria-hidden className={cn('size-1.5 shrink-0 rounded-full', DOTS[tone])} />
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}
