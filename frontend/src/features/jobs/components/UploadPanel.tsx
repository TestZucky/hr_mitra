import { Card } from '@/components/ui/Card';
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
  // The card is still shown, as it will be once there is — just not usable,
  // with the reason on hover. This screen only exists once an opening does
  // (the first run replaces it), so the step missing is publishing one, not
  // creating one.
  if (targets.jobs.length === 0) {
    return (
      <CvUploadCard
        jobId={null}
        unavailable="Publish at least 1 job opening to add CVs"
        className="mb-0"
      />
    );
  }

  return <CvUploadCard jobId={null} onUploaded={onUploaded} className="mb-0" />;
}
