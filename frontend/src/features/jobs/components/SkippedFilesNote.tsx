import type { ApplicationSummary } from '@/types';

/**
 * The uploaded files that were not CVs (2026-10-05), by name, so a real CV
 * misjudged as something else is seen rather than lost. Each one's reason on
 * hover. Shown on an opening's page and on the candidates list.
 */
export function SkippedFilesNote({
  skipped,
}: {
  skipped: Pick<ApplicationSummary, 'id' | 'cvFileName' | 'failureReason'>[];
}) {
  if (skipped.length === 0) return null;
  return (
    <p className="text-[12px] text-ink-muted" role="status">
      {skipped.length === 1
        ? 'Skipped 1 file that was not a CV: '
        : `Skipped ${skipped.length} files that were not CVs: `}
      {skipped.map((file, index) => (
        <span key={file.id}>
          {index > 0 && ', '}
          <span title={file.failureReason ?? undefined} className="font-medium text-ink">
            {file.cvFileName}
          </span>
        </span>
      ))}
      .
    </p>
  );
}
