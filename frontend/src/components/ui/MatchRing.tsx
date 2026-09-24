import { cn } from '@/lib/cn';

/**
 * A candidate's match %, as a ring filled that far round (T39.3, D17).
 *
 * **The number is always written in it**, so the fill is a reading aid and
 * never the only way to tell 58 from 62. With no % — a CV nothing has
 * screened, or one screened before T39 — it shows an empty ring and a dash,
 * rather than a 0 that would read as a result.
 */

const SIZES = {
  sm: { box: 40, stroke: 3.5, text: 'text-[10px]' },
  lg: { box: 64, stroke: 6, text: 'text-[15px]' },
} as const;

interface MatchRingProps {
  percent: number | null;
  size?: keyof typeof SIZES;
  className?: string;
}

export function MatchRing({ percent, size = 'sm', className }: MatchRingProps) {
  const { box, stroke, text } = SIZES[size];
  const radius = (box - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const filled = percent === null ? 0 : Math.min(Math.max(percent, 0), 100) / 100;

  return (
    <span
      role="img"
      aria-label={percent === null ? 'No match score' : `${percent}% match`}
      className={cn('relative inline-flex shrink-0 items-center justify-center', className)}
      style={{ width: box, height: box }}
    >
      <svg
        width={box}
        height={box}
        viewBox={`0 0 ${box} ${box}`}
        aria-hidden
        className="-rotate-90"
      >
        <circle
          cx={box / 2}
          cy={box / 2}
          r={radius}
          fill="none"
          strokeWidth={stroke}
          className="stroke-line"
        />
        {percent !== null && (
          <circle
            cx={box / 2}
            cy={box / 2}
            r={radius}
            fill="none"
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={circumference * (1 - filled)}
            className="stroke-primary transition-[stroke-dashoffset] duration-500 motion-reduce:transition-none"
          />
        )}
      </svg>
      <span
        aria-hidden
        className={cn(
          'absolute font-semibold tabular-nums',
          text,
          percent === null ? 'text-ink-faint' : 'text-ink',
        )}
      >
        {percent === null ? '—' : `${percent}%`}
      </span>
    </span>
  );
}
