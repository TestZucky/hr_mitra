import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { Candidate, ScreeningStatus } from '@/types';

const STATUS_STATS: { label: string; status: ScreeningStatus; tone: string }[] = [
  { label: 'Pass', status: 'PASS', tone: 'text-pass' },
  { label: 'Review', status: 'REVIEW', tone: 'text-review' },
  { label: 'Reject', status: 'REJECT', tone: 'text-reject' },
  { label: 'Pending', status: 'Pending', tone: 'text-ink-subtle' },
];

export function JobStats({ candidates }: { candidates: Candidate[] }) {
  const stats = [
    { label: 'Total', count: candidates.length, tone: 'text-ink-muted' },
    ...STATUS_STATS.map(({ label, status, tone }) => ({
      label,
      tone,
      count: candidates.filter((candidate) => candidate.screeningStatus === status).length,
    })),
  ];

  return (
    <div className="mb-6 grid grid-cols-3 gap-3 sm:flex">
      {stats.map((stat) => (
        <Card key={stat.label} className="min-w-[90px] px-[18px] py-3">
          <div
            className={cn('text-[20px] font-semibold tracking-[-0.5px] tabular-nums', stat.tone)}
          >
            {stat.count}
          </div>
          <div className="mt-0.5 text-[12px] text-ink-muted">{stat.label}</div>
        </Card>
      ))}
    </div>
  );
}
