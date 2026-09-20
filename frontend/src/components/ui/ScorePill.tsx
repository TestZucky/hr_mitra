import { cn } from '@/lib/cn';

const PASS_THRESHOLD = 80;
const REVIEW_THRESHOLD = 60;

function scoreTone(score: number): string {
  if (score >= PASS_THRESHOLD) return 'text-pass';
  if (score >= REVIEW_THRESHOLD) return 'text-review';
  return 'text-reject';
}

export function ScorePill({ score }: { score: number | null }) {
  if (score === null) return <span className="text-[13px] text-ink-subtle">—</span>;

  return (
    <span className={cn('text-[13px] font-semibold tabular-nums', scoreTone(score))}>{score}</span>
  );
}
