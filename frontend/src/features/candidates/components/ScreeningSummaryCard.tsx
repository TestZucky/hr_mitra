import { Check, CircleAlert, Clock, type LucideIcon } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { Candidate } from '@/types';

interface PointListProps {
  icon: LucideIcon;
  title: string;
  points: string[];
  tone: string;
  className?: string;
}

function PointList({ icon: Icon, title, points, tone, className }: PointListProps) {
  if (points.length === 0) return null;

  return (
    <div className={className}>
      <div className={cn('mb-2 flex items-center gap-1.5 text-[12px] font-medium', tone)}>
        <Icon size={13} strokeWidth={2} /> {title}
      </div>
      <ul>
        {points.map((point) => (
          <li key={point} className="flex items-start gap-2 py-[3px] text-[13px] text-ink-body">
            <span aria-hidden="true" className={cn('mt-px shrink-0', tone)}>
              ·
            </span>
            {point}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ScreeningSummaryCard({ candidate }: { candidate: Candidate }) {
  if (!candidate.screeningEvidence) {
    return (
      <Card className="mb-4 p-8 text-center">
        <Clock size={24} strokeWidth={1.5} className="mx-auto mb-2 text-ink-faint" />
        <div className="text-[13px] font-medium text-ink-muted">Screening in progress</div>
        <div className="mt-1 text-[12px] text-ink-subtle">
          AI is reviewing the resume. This typically takes 1–2 minutes.
        </div>
      </Card>
    );
  }

  return (
    <Card className="mb-4 p-4 sm:p-6">
      <h2 className="mb-3.5 text-[13px] font-medium text-ink">AI Screening Summary</h2>
      <p className="mb-4 text-[13px] leading-[1.7] text-ink-body">{candidate.screeningEvidence}</p>
      <PointList
        icon={Check}
        title="Key strengths"
        points={candidate.keyStrengths}
        tone="text-pass"
        className="mb-4 last:mb-0"
      />
      <PointList
        icon={CircleAlert}
        title="Points of concern"
        points={candidate.concerns}
        tone="text-reject"
      />
    </Card>
  );
}
