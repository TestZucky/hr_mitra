import { ArrowRight, Plus } from 'lucide-react';
import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { paths } from '@/routes/paths';
import type { UploadTargets } from '../useUploadTargets';
import { CvUploadCard } from './CvUploadCard';

/**
 * Sending CVs without opening a job first.
 *
 * **Why it is here at all.** Uploading is the thing an HR does most often, and
 * it used to live one level down: open the list, find the opening, click into
 * it, scroll past the requirements, drop the files. Beside the list it is the
 * files and one dropdown — and the dropdown is usually already right, because
 * the opening somebody is hiring for is almost always the one they made last.
 *
 * **There is no picker.** There was one — "Uploading for", above the drop zone
 * — and its default was right nearly every time, because the opening somebody
 * is hiring for is almost always the one they made last. A question whose
 * answer is already known is a click charged for nothing. The destination is
 * named inside the card instead, and an opening that is not the newest is
 * loaded from its own page, where the answer cannot be in doubt.
 */
export function UploadPanel({
  targets,
  onUploaded,
}: {
  targets: UploadTargets;
  /** The list beside this one holds the same openings; a batch landing changes
   * nothing about them, but the candidate counts inside them do move. */
  onUploaded?: () => void;
}) {
  // The newest opening. `useUploadTargets` keeps the API's order, which is
  // newest first, and the one you are hiring for is almost always the one you
  // just created.
  const chosen = targets.jobs[0];

  if (targets.isLoading) {
    return (
      <Card className="px-5 py-14 text-center text-[13px] text-ink-muted">Loading openings…</Card>
    );
  }

  if (!chosen) {
    return (
      <Card className="px-5 py-8 text-center">
        <div className="text-[14px] font-semibold text-ink">Nowhere to send CVs yet</div>
        <p className="mx-auto mt-1.5 max-w-[34ch] text-[13px] leading-[1.6] text-ink-muted">
          Every opening you have is closed or archived, and neither takes CVs. Open a new one and
          this is where you drop them.
        </p>
        <Link to={paths.createJob} className={buttonStyles({ className: 'mt-5' })}>
          <Plus size={15} strokeWidth={2} /> Create opening
        </Link>
      </Card>
    );
  }

  return (
    <CvUploadCard
      jobId={chosen.id}
      jobStatus={chosen.status}
      onUploaded={onUploaded}
      className="mb-0"
      whenAdded={
        // The results are not on this screen. Somebody who has just sent thirty
        // CVs is going to look at them, and this is the one click it takes.
        <Link
          to={paths.jobDetail(chosen.id)}
          className={buttonStyles({ variant: 'quiet', size: 'sm' })}
        >
          See candidates <ArrowRight size={13} strokeWidth={2} aria-hidden />
        </Link>
      }
      destination={chosen.title}
    />
  );
}
