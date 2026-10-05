import { Loader } from 'lucide-react';
import { useEffect } from 'react';
import { Navigate, useParams } from 'react-router';
import { PageHeader } from '@/components/ui/PageHeader';
import { paths } from '@/routes/paths';
import { fetchJob } from './api';
import { OpeningForm } from './components/OpeningForm';
import { useJob } from './useJob';
import { READING_POLL_MS } from './useRequirements';

/**
 * A draft made from a JD alone, on its way to being an opening (JD-first,
 * 2026-10-05).
 *
 * **Waits while the JD is read**, a few seconds, asking again on the same
 * clock the summary does, then shows the opening's form filled in from it to
 * check and save. A JD nobody could read still gets the form, empty, rather
 * than a dead end. Once saved the opening is reviewed, and this address sends
 * anybody who comes back to it to the opening itself.
 */
export function JobSetupPage() {
  const { jobId = '' } = useParams();
  const { job, status, error, retry, apply } = useJob(jobId);
  const reading = job?.requirementsStatus === 'PENDING';

  // Asked again in place, so the page does not blink to "Loading" each time;
  // a failed ask falls back to the hook's own retry.
  useEffect(() => {
    if (!reading) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      fetchJob(jobId, controller.signal)
        .then(apply)
        .catch(() => {
          if (!controller.signal.aborted) retry();
        });
    }, READING_POLL_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [reading, job, jobId, apply, retry]);

  if (job?.reviewedAt) return <Navigate to={paths.jobDetail(job.id)} replace />;

  return (
    <div className="mx-auto max-w-[760px] p-4 sm:p-6 lg:p-10">
      <PageHeader
        title="Check the details"
        subtitle="Read from your job description. Fix anything that is wrong, fill in what is missing, then save."
        backTo={paths.jobs}
        className="mb-7"
      />
      {job === null ? (
        <p className="py-12 text-center text-[14px] text-ink-muted">
          {status === 'error' ? (error?.message ?? 'Something went wrong.') : 'Loading…'}
        </p>
      ) : reading ? (
        <div
          role="status"
          className="flex items-center justify-center gap-2.5 rounded-lg border border-line bg-surface px-5 py-14 text-[14px] text-ink-muted"
        >
          <Loader size={16} strokeWidth={2} className="animate-spin text-ink-faint" aria-hidden />
          Reading your job description… this takes a few seconds.
        </div>
      ) : (
        <OpeningForm key={job.id} draft={job} submitLabel="Save as draft" cancelTo={paths.jobs} />
      )}
    </div>
  );
}
