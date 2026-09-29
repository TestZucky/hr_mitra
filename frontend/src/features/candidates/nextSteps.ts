import { Check, Phone, X, type LucideIcon } from 'lucide-react';
import type { ApplicationDetail, HrVerdict } from '@/types';

/** The steps `DecisionPanel` offers (D23), its own module so the candidate
 * page can ask whether there are any before giving them a bar of their own. */
export interface Choice {
  verdict: HrVerdict;
  label: string;
  icon: LucideIcon;
  /** Moving somebody on is what this page is for, so it leads. */
  variant: 'primary' | 'ghost';
  /** Set for a step against the AI's rejection (2026-09-29): what the HR is
   * asked to confirm first. */
  overrides?: string;
}

const REJECT: Choice = { verdict: 'REJECTED', label: 'Reject', icon: X, variant: 'ghost' };

/** What can be pressed for this candidate, as they stand now.
 * `interviewFailed`: their latest AI interview was scored FAIL, which is what
 * rejected them, and the HR may overrule it. */
export function nextSteps(application: ApplicationDetail, interviewFailed = false): Choice[] {
  if (application.status === 'SCREENED' && application.screening?.decision === 'REJECT') {
    return [
      {
        verdict: 'TELEPHONIC_ROUND',
        label: 'Move to telephonic round anyway',
        icon: Phone,
        variant: 'ghost',
        overrides: 'The AI analysis rejected this CV.',
      },
    ];
  }
  if (application.status === 'REJECTED' && interviewFailed) {
    return [
      {
        verdict: 'SHORTLISTED',
        label: 'Shortlist anyway',
        icon: Check,
        variant: 'ghost',
        overrides: 'The AI interview did not pass this candidate.',
      },
    ];
  }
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
        label: 'Shortlist',
        icon: Check,
        variant: 'primary',
      },
      REJECT,
    ];
  }
  return [];
}
