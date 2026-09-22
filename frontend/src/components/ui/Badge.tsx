import { cn } from '@/lib/cn';
import type { CallStatus, HrVerdict, JobStatus, ScreeningStatus } from '@/types';

type BadgeStatus = JobStatus | ScreeningStatus | CallStatus | HrVerdict;

const TONES = {
  positive: 'bg-pass-tint text-pass',
  warning: 'bg-review-tint text-review',
  negative: 'bg-reject-tint text-reject',
  info: 'bg-info-tint text-info',
  neutral: 'bg-neutral-tint text-ink-muted',
} as const;

const STATUS_TONE: Record<BadgeStatus, keyof typeof TONES> = {
  PASS: 'positive',
  REVIEW: 'warning',
  REJECT: 'negative',
  Pending: 'neutral',
  DRAFT: 'neutral',
  OPEN: 'positive',
  CLOSED: 'negative',
  Completed: 'positive',
  Scheduled: 'info',
  'In Progress': 'warning',
  Cancelled: 'negative',
  // The HR's verdict, which is not the engine's — `PASS` and `SHORTLISTED`
  // share a tone because they mean the same thing to whoever is reading, and
  // differ in who decided it.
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
  OPEN: 'Open',
  CLOSED: 'Closed',
  SHORTLISTED: 'Shortlisted',
  REJECTED: 'Rejected',
};

export function Badge({ status }: { status: BadgeStatus }) {
  return (
    <span
      className={cn(
        'rounded-sm px-2 py-0.5 text-[12px] font-medium whitespace-nowrap',
        TONES[STATUS_TONE[status]],
      )}
    >
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}
