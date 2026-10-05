import { PageHeader } from '@/components/ui/PageHeader';
import { PaidPlanLink } from '@/features/plan/PaidPlanLink';
import { leftOf, runningLow, useFreePlan, usedUp } from '@/features/plan/useFreePlan';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import type { Allowance } from '@/types';
import { useSearchParams } from 'react-router';
import { JdStart } from './components/JdStart';
import { OpeningForm } from './components/OpeningForm';
import { useJob } from './useJob';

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
  // `?from=` an opening's id: Duplicate (2026-10-02), the form filled in from it.
  const [params] = useSearchParams();
  const from = params.get('from') ?? '';
  const source = useJob(from);
  const copying = from !== '' && source.job !== null;

  return (
    <div className="mx-auto max-w-[760px] p-4 sm:p-6 lg:p-10">
      <PageHeader
        title={copying ? 'Duplicate an opening' : 'Create an opening'}
        subtitle={
          copying
            ? `Filled in from “${source.job?.title}”. Change what is different, then save.`
            : 'Start with the job description. We fill in the rest for you to check.'
        }
        backTo={copying ? paths.jobDetail(from) : paths.jobs}
        className="mb-7"
      />
      {freePlan !== null && <FreeOpeningsLeft jobs={freePlan.jobs} />}
      {from !== '' && source.status === 'loading' ? (
        <p className="py-12 text-center text-[14px] text-ink-muted">Loading the opening…</p>
      ) : copying ? (
        // Keyed, so the copy fills the form once it has loaded.
        <OpeningForm
          key={from}
          submitLabel="Save as draft"
          cancelTo={paths.jobDetail(from)}
          copyOf={source.job ?? undefined}
        />
      ) : (
        // JD-first (2026-10-05): the description, then its form filled in.
        <JdStart />
      )}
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
