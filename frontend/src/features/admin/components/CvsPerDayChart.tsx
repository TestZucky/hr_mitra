import { useState } from 'react';
import { Card, CardHeader } from '@/components/ui/Card';
import { cn } from '@/lib/cn';

interface CvsPerDayChartProps {
  /** Oldest first, one entry per UTC day, empty days included. */
  perDay: { day: string; count: number }[];
}

/**
 * CVs uploaded per day, as columns on one baseline.
 *
 * **Hand-built rather than a chart library**: thirty columns and one axis are
 * a few divs, and a dependency for them would outweigh the page. One series,
 * so no legend — the header says what is plotted. Each column's whole height
 * is its hover target, the value is in the tooltip, and the same numbers are
 * in a table for a screen reader, so nothing is only in the picture.
 */
export function CvsPerDayChart({ perDay }: CvsPerDayChartProps) {
  const [hovered, setHovered] = useState<number | null>(null);
  const top = niceCeiling(Math.max(0, ...perDay.map(({ count }) => count)));
  const point = hovered === null ? null : perDay[hovered];

  return (
    <Card>
      <CardHeader>
        CVs uploaded per day
        <span className="ml-2 text-[12.5px] font-normal text-ink-muted">Last 30 days, UTC</span>
      </CardHeader>
      <div className="px-5 pt-12 pb-4">
        <div className="flex gap-2" aria-hidden>
          {/* The axis: the top and the baseline, which is all a count of
              uploads needs — the exact value is one hover away. */}
          <div className="flex h-40 w-7 shrink-0 flex-col justify-between text-right text-[11px] leading-none text-ink-subtle tabular-nums">
            <span>{top}</span>
            <span>0</span>
          </div>
          <div
            className="relative flex h-40 min-w-0 flex-1 items-end gap-[2px] border-t border-b border-line-soft"
            onPointerLeave={() => setHovered(null)}
          >
            {perDay.map(({ day, count }, index) => (
              <div
                key={day}
                data-testid="cv-day"
                className="flex h-full min-w-0 flex-1 items-end justify-center"
                onPointerEnter={() => setHovered(index)}
                onPointerDown={() => setHovered(index)}
              >
                {count > 0 && (
                  <div
                    className={cn(
                      'w-full max-w-[24px] rounded-t-[4px] bg-primary transition-opacity',
                      hovered !== null && hovered !== index && 'opacity-40',
                    )}
                    style={{ height: `${(count / top) * 100}%` }}
                  />
                )}
              </div>
            ))}
            {point && hovered !== null && (
              <div
                className="pointer-events-none absolute -top-2 z-10 -translate-x-1/2 -translate-y-full rounded-control border border-line bg-surface px-2.5 py-1.5 text-[12px] whitespace-nowrap text-ink shadow-sm"
                // Kept inside the plot at either end rather than centred off it.
                style={{
                  left: `${Math.min(88, Math.max(12, ((hovered + 0.5) / perDay.length) * 100))}%`,
                }}
              >
                <span className="text-ink-muted">{formatDay(point.day)}</span>
                <span className="ml-2 font-semibold tabular-nums">
                  {point.count} {point.count === 1 ? 'CV' : 'CVs'}
                </span>
              </div>
            )}
          </div>
        </div>
        {perDay.length > 0 && (
          <div className="mt-2 ml-9 flex justify-between text-[11px] text-ink-subtle" aria-hidden>
            <span>{formatDay(perDay[0].day)}</span>
            <span>Today</span>
          </div>
        )}
        <table className="sr-only">
          <caption>CVs uploaded per day, last 30 days</caption>
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col">CVs</th>
            </tr>
          </thead>
          <tbody>
            {perDay.map(({ day, count }) => (
              <tr key={day}>
                <td>{formatDay(day)}</td>
                <td>{count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

/** The axis top: the peak rounded up to 1, 2 or 5 times a power of ten, and
 * never below 1 — an empty month still needs a scale to draw zeros on. */
function niceCeiling(peak: number): number {
  if (peak <= 1) return 1;
  const magnitude = 10 ** Math.floor(Math.log10(peak));
  const step = [1, 2, 5, 10].find((multiple) => multiple * magnitude >= peak) ?? 10;
  return step * magnitude;
}

/** `"2026-09-25"` -> `"25 Sept"`, read as the UTC date the API means. */
function formatDay(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  });
}
