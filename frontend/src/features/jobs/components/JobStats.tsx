import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { ApplicationStats } from '@/types';

/**
 * How the opening's CVs are doing, over the whole opening.
 *
 * **Counted by the API, not from the page** (T20.1). They were counted here
 * from one page of a hundred (T14.4), which held only because the free
 * allowance is a quarter of that — a screen showing twenty rows above a total
 * of four hundred was a contradiction waiting for the first real pipeline.
 *
 * They also do not move when the list is filtered: these are what the filters
 * are *chosen* from, and a count that shrank as you narrowed would be telling
 * you the size of the page you are already looking at.
 *
 * "Pending" is every CV without a decision — waiting, being screened, or one
 * that could not be read. They are one number because the question the tile
 * answers is "how many do I not have an answer for", and the rows below say
 * which is which.
 */

const TILES: { label: string; of: keyof ApplicationStats; tone: string }[] = [
  { label: 'Total', of: 'total', tone: 'text-ink-muted' },
  { label: 'Pass', of: 'passed', tone: 'text-pass' },
  { label: 'Review', of: 'review', tone: 'text-review' },
  { label: 'Reject', of: 'rejected', tone: 'text-reject' },
  { label: 'Pending', of: 'pending', tone: 'text-ink-subtle' },
];

export function JobStats({ stats }: { stats: ApplicationStats | null }) {
  return (
    <div className="mb-6 grid grid-cols-3 gap-3 sm:flex">
      {TILES.map((tile) => (
        <Card key={tile.label} className="min-w-[90px] px-[18px] py-3">
          <div
            className={cn('text-[20px] font-semibold tracking-[-0.5px] tabular-nums', tile.tone)}
          >
            {/* An em dash until the first answer arrives. A zero would be a
                number somebody could act on, and it would be a made-up one. */}
            {stats === null ? <span className="text-ink-faint">—</span> : stats[tile.of]}
          </div>
          <div className="mt-0.5 text-[12px] text-ink-muted">{tile.label}</div>
        </Card>
      ))}
    </div>
  );
}
