import { PageHeader } from '@/components/ui/PageHeader';
import { PaidPlanLink } from '@/features/plan/PaidPlanLink';
import { leftOf, runningLow, useFreePlan, usedUp } from '@/features/plan/useFreePlan';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import type { Allowance } from '@/types';
import { OpeningForm } from './components/OpeningForm';

/**
 * Creating an opening when there are already others.
 *
 * The form itself is `OpeningForm`, shared with the screen a new account lands
 * on, the two used to be a form and a half-form that handed a job description
 * to it, which is how they drifted apart. This page is the header, the back
 * link and nothing else.
 */
export function CreateJobPage() {
  const { freePlan } = useFreePlan();

  return (
    <div className="mx-auto max-w-[760px] p-4 sm:p-6 lg:p-10">
      <PageHeader
        title="Create an opening"
        subtitle="Two minutes now, and every CV that arrives is screened against it."
        backTo={paths.jobs}
        className="mb-7"
      />
      {freePlan !== null && <FreeOpeningsLeft jobs={freePlan.jobs} />}
      <OpeningForm submitLabel="Save as draft" cancelTo={paths.jobs} />
    </div>
  );
}

/** The free plan's openings, said before the form is filled in rather than
 * only when saving it is refused. */
function FreeOpeningsLeft({ jobs }: { jobs: Allowance }) {
  if (usedUp(jobs)) {
    return (
      <p
        role="status"
        className="mb-5 rounded-control border border-review-line bg-review-tint px-3.5 py-3 text-[13px] text-ink-body"
      >
        You&apos;ve created all {jobs.allowance} job openings the free plan includes, so a new one
        can&apos;t be saved. <PaidPlanLink />.
      </p>
    );
  }
  return (
    <p className={cn('mb-5 text-[12px]', runningLow(jobs) ? 'text-review' : 'text-ink-subtle')}>
      {leftOf(jobs)} of {jobs.allowance} free job openings left
    </p>
  );
}
