import { ChevronLeft, ChevronRight } from 'lucide-react';
import { Button } from './Button';

/**
 * "Showing 26–50 of 124" and the two buttons either side of it.
 *
 * `total` only when it is known for exactly this list — the whole of an
 * opening, unfiltered. A count of something else beside a filtered page would
 * be a number that does not add up.
 */
export function Pager({
  index,
  pageSize,
  shown,
  total,
  hasPrevious,
  hasNext,
  onPrevious,
  onNext,
  label,
}: {
  index: number;
  pageSize: number;
  /** Rows on this page. */
  shown: number;
  total?: number | null;
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
  /** What is being paged, for the navigation's accessible name. */
  label: string;
}) {
  if (!hasPrevious && !hasNext) return null;
  const first = index * pageSize + 1;
  const last = index * pageSize + shown;

  return (
    <nav aria-label={label} className="mt-4 flex flex-wrap items-center justify-between gap-3">
      <p className="text-[12.5px] text-ink-muted tabular-nums">
        Showing {first}–{last}
        {total != null && ` of ${total}`}
      </p>
      <div className="flex gap-2">
        <Button variant="ghost" size="sm" onClick={onPrevious} disabled={!hasPrevious}>
          <ChevronLeft size={14} strokeWidth={2} aria-hidden /> Previous
        </Button>
        <Button variant="ghost" size="sm" onClick={onNext} disabled={!hasNext}>
          Next <ChevronRight size={14} strokeWidth={2} aria-hidden />
        </Button>
      </div>
    </nav>
  );
}
