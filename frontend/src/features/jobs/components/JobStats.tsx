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
 *
 * **They are badges carrying a number, not cards.** Five white cards across
 * the top read as five panels of content and took the weight of the page
 * before anything had been screened; these are the same shape and the same
 * colours as the status badge beside the job title, so a row of them reads as
 * labels — which is what a count is. The tint is never alone: each carries the
 * dot from `Badge`, because `pass-tint` and `review-tint` are a few points of
 * hue apart and about one in twelve men cannot tell them from each other.
 */

type Tone = 'total' | 'pass' | 'review' | 'reject' | 'pending';

const TONES: Record<Tone, string> = {
  total: 'border-line bg-surface text-ink',
  pass: 'border-pass-line bg-pass-tint text-pass',
  review: 'border-review-line bg-review-tint text-review',
  reject: 'border-reject-line bg-reject-tint text-reject',
  pending: 'border-line bg-surface-muted text-ink-muted',
};

const DOTS: Record<Tone, string> = {
  total: 'bg-ink-subtle',
  pass: 'bg-pass',
  review: 'bg-review',
  reject: 'bg-reject',
  pending: 'bg-ink-faint',
};

const TILES: { label: string; of: keyof ApplicationStats; tone: Tone }[] = [
  { label: 'Total', of: 'total', tone: 'total' },
  { label: 'Pass', of: 'passed', tone: 'pass' },
  { label: 'Review', of: 'review', tone: 'review' },
  { label: 'Reject', of: 'rejected', tone: 'reject' },
  { label: 'Pending', of: 'pending', tone: 'pending' },
];

export function JobStats({ stats }: { stats: ApplicationStats | null }) {
  return (
    <div className="mb-6 flex flex-wrap gap-2.5">
      {TILES.map(({ label, of, tone }) => (
        <span
          key={label}
          className={cn(
            'inline-flex items-center gap-2 rounded-md border px-3 py-1.5 whitespace-nowrap',
            TONES[tone],
          )}
        >
          <span aria-hidden className={cn('size-1.5 shrink-0 rounded-full', DOTS[tone])} />
          <span className="text-[13px] font-medium">{label}</span>
          <span className="text-[15px] font-semibold tracking-[-0.3px] tabular-nums">
            {/* An em dash until the first answer arrives. A zero would be a
                number somebody could act on, and it would be a made-up one. */}
            {stats === null ? <span className="text-ink-faint">—</span> : stats[of]}
          </span>
        </span>
      ))}
    </div>
  );
}
