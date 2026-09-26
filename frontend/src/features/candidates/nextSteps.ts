import { Check, Phone, X, type LucideIcon } from 'lucide-react';
import type { ApplicationDetail, HrVerdict } from '@/types';

/** The steps `DecisionPanel` offers (D23) — its own module so the candidate
 * page can ask whether there are any before giving them a bar of their own. */
interface Choice {
  verdict: HrVerdict;
  label: string;
  icon: LucideIcon;
  /** Moving somebody on is what this page is for, so it leads. */
  variant: 'primary' | 'ghost';
}

const REJECT: Choice = { verdict: 'REJECTED', label: 'Reject', icon: X, variant: 'ghost' };

/** What can be pressed for this candidate, as they stand now. */
export function nextSteps(application: ApplicationDetail): Choice[] {
  if (application.status === 'SCREENED' && application.screening?.decision === 'REVIEW') {
    return [
      {
        verdict: 'TELEPHONIC_ROUND',
        label: 'Move to telephonic round',
        icon: Phone,
        variant: 'primary',
      },
      REJECT,
    ];
  }
  if (application.status === 'TELEPHONIC_ROUND') {
    return [
      {
        verdict: 'SHORTLISTED',
        label: 'Move to physical interview',
        icon: Check,
        variant: 'primary',
      },
      REJECT,
    ];
  }
  return [];
}
