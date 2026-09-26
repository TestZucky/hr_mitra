import { cn } from '@/lib/cn';

/**
 * A labelled fraction as a bar: what it counts on the left, the figure on the
 * right, the bar under both.
 *
 * `role="progressbar"` so a screen reader hears a value rather than a
 * coloured box. With no total the bar stays empty and the figure is an em
 * dash — a 0% would be a claim about CVs that do not exist.
 */
export function ProgressBar({
  label,
  value,
  total,
  figure,
  tone = 'bg-primary',
  className,
}: {
  label: string;
  value: number;
  total: number;
  /** What to print on the right; the percentage when left out. */
  figure?: string;
  tone?: string;
  className?: string;
}) {
  const percent = total > 0 ? Math.round((value / total) * 100) : 0;

  return (
    <div className={className}>
      <div className="mb-1.5 flex items-baseline justify-between gap-2 text-[12px]">
        <span className="text-ink-muted">{label}</span>
        <span className="font-medium text-ink tabular-nums">
          {total > 0 ? (figure ?? `${percent}%`) : <span className="text-ink-faint">—</span>}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-1.5 overflow-hidden rounded-full bg-surface-active"
      >
        <div
          className={cn('h-full rounded-full transition-[width] duration-500 ease-out-quint', tone)}
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  );
}
