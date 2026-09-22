import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { formatDateTime } from '@/lib/format';
import type { ScreeningRun } from '@/types';

/**
 * Every screening before the one that stands.
 *
 * A CV can be screened more than once — a retry after a failure, or a rerun
 * after the requirements were corrected (T17.4) — and each run is kept rather
 * than overwritten. **Showing them is what makes a changed verdict
 * explicable**: an HR who remembers a REJECT and now sees a PASS should be
 * able to see that the opening changed underneath it, not wonder whether they
 * misread it the first time.
 *
 * It says which model and which prompt produced each run, because that is the
 * difference between "the engine changed its mind" and "the engine was
 * changed". A run the rules settled on their own has neither, and says so.
 */
export function ScreeningHistoryCard({ runs }: { runs: ScreeningRun[] }) {
  // The first of `history` is the screening already shown in full above, so
  // only the ones it replaced belong here. One run means nothing to compare.
  const earlier = runs.slice(1);
  if (earlier.length === 0) return null;

  return (
    <Card className="mb-4 p-4 sm:p-6">
      <h2 className="text-[13px] font-medium text-ink">Earlier screenings</h2>
      <p className="mt-0.5 text-[12px] text-ink-faint">
        Kept as they were. The one above is what stands.
      </p>
      <ol className="mt-3 flex flex-col gap-3">
        {earlier.map((run) => (
          <li key={run.id} className="border-l-2 border-line pl-3">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <Badge status={run.decision} />
              <span className="text-[12px] text-ink-muted">{formatDateTime(run.createdAt)}</span>
              <span className="text-[12px] text-ink-faint">{provenance(run)}</span>
            </div>
            <p className="mt-1 text-[13px] leading-[1.6] text-ink-body">{run.reason}</p>
          </li>
        ))}
      </ol>
    </Card>
  );
}

/** What produced a run. Null for both means no model was asked: the rules
 * settled it, or there was nothing readable to send. */
function provenance(run: ScreeningRun): string {
  if (run.modelName === null) return 'decided by the rules alone';
  return run.promptVersion === null ? run.modelName : `${run.modelName} · ${run.promptVersion}`;
}
