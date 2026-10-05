import {
  CalendarCheck,
  FileCheck,
  FileSearch,
  FileUp,
  FileWarning,
  FileX,
  Phone,
  UserX,
  type LucideIcon,
} from 'lucide-react';
import type { CandidateSummary } from '@/types';

/**
 * The last thing that happened to a candidate, read from where they are now.
 *
 * **No times.** Nothing on the list records when a candidate moved, so the
 * feed says what happened and in which order, newest first, the list's own
 * order, and leaves "2 min ago" to the day something records it.
 */
export interface Activity {
  icon: LucideIcon;
  text: string;
  /** Badge colours for the icon: text and background. */
  tone: string;
}

const PASS = 'bg-pass-tint text-pass';
const REVIEW = 'bg-review-tint text-review';
const REJECT = 'bg-reject-tint text-reject';
const NEUTRAL = 'bg-surface-active text-ink-muted';

export function activityOf(candidate: CandidateSummary): Activity {
  switch (candidate.status) {
    case 'UPLOADED':
    case 'PROCESSING':
      return { icon: FileUp, text: 'CV added · AI analysis in progress', tone: NEUTRAL };
    case 'FAILED':
      return { icon: FileWarning, text: 'CV could not be read', tone: REVIEW };
    case 'NOT_A_CV':
      return { icon: FileWarning, text: 'Not a CV · Skipped', tone: NEUTRAL };
    case 'TELEPHONIC_ROUND':
      return { icon: Phone, text: 'Moved to the telephonic round', tone: PASS };
    case 'SHORTLISTED':
      return { icon: CalendarCheck, text: 'Shortlisted', tone: PASS };
    case 'REJECTED':
      return { icon: UserX, text: 'Rejected', tone: REJECT };
    case 'SCREENED':
      if (candidate.decision === 'PASS') {
        return { icon: FileCheck, text: 'CV screened · Passed', tone: PASS };
      }
      if (candidate.decision === 'REJECT') {
        return { icon: FileX, text: 'CV screened · Rejected', tone: REJECT };
      }
      return { icon: FileSearch, text: 'CV screened · Needs your review', tone: REVIEW };
  }
}
