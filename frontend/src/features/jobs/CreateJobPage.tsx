import { PageHeader } from '@/components/ui/PageHeader';
import { paths } from '@/routes/paths';
import { OpeningForm } from './components/OpeningForm';

/**
 * Creating an opening when there are already others.
 *
 * The form itself is `OpeningForm`, shared with the screen a new account lands
 * on — the two used to be a form and a half-form that handed a job description
 * to it, which is how they drifted apart. This page is the header, the back
 * link and nothing else.
 */
export function CreateJobPage() {
  return (
    <div className="mx-auto max-w-[760px] p-4 sm:p-6 lg:p-10">
      <PageHeader
        title="Create an opening"
        subtitle="Two minutes now, and every CV that arrives is screened against it."
        backTo={paths.jobs}
        className="mb-7"
      />
      <OpeningForm submitLabel="Save as draft" cancelTo={paths.jobs} />
    </div>
  );
}
