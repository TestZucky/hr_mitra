import { Plus } from 'lucide-react';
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
 * it, scroll past the requirements, drop the files.
 *
 * **No opening is chosen, or named** (T35.1). It used to send every CV to the
 * newest opening and say so in a line under the title — right when an HR has
 * one opening and wrong as often as not when they have several. Now the CVs go
 * to none, and the server matches each one to the opening it fits best, so the
 * card is the same one an opening's own page shows.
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
  if (targets.isLoading) {
    return (
      <Card className="px-5 py-14 text-center text-[13px] text-ink-muted">Loading openings…</Card>
    );
  }

  // Nothing to match a CV to, so every one would come back as "didn't match".
  // Said before the upload rather than after thirty of them.
  if (targets.jobs.length === 0) {
    return (
      <Card className="px-5 py-8 text-center">
        <div className="text-[14px] font-semibold text-ink">Nowhere to send CVs yet</div>
        <p className="mx-auto mt-1.5 max-w-[36ch] text-[13px] leading-[1.6] text-ink-muted">
          CVs dropped here go to an opening that is actively recruiting, and none is. Publish a
          draft or resume a paused one, or create a new opening.
        </p>
        <Link to={paths.createJob} className={buttonStyles({ className: 'mt-5' })}>
          <Plus size={15} strokeWidth={2} /> Create opening
        </Link>
      </Card>
    );
  }

  return <CvUploadCard jobId={null} onUploaded={onUploaded} className="mb-0" />;
}
