import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { LabeledValue } from '@/components/ui/LabeledValue';
import type { Candidate, Job, ScreeningStatus } from '@/types';

interface CandidateProfileCardProps {
  candidate: Candidate;
  job: Job;
  /** Current HR decision, which may differ from the AI screening result. */
  status: ScreeningStatus;
}

export function CandidateProfileCard({ candidate, job, status }: CandidateProfileCardProps) {
  const details: [label: string, value: string][] = [
    ['Location', candidate.location],
    ['Experience', `${candidate.experienceYears} years`],
    ['Notice period', candidate.noticePeriod],
    ['Current CTC', `₹${candidate.currentCTC}`],
    ['Expected CTC', `₹${candidate.expectedCTC}`],
    ['Applying for', job.title],
  ];

  return (
    <Card className="mb-4 p-4 sm:p-6">
      <div className="mb-5 flex items-start gap-4">
        <Avatar name={candidate.name} size="lg" />
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <h1 className="text-[17px] font-semibold text-ink">{candidate.name}</h1>
            {/* The HR's verdict, not the engine's. What the engine decided, and
                the evidence for it, is the screening card's — and there is no
                score beside either of them any more (T14.5). */}
            <Badge status={status} />
          </div>
          <div className="text-[13px] text-ink-muted">
            {candidate.currentRole} · {candidate.currentCompany}
          </div>
          <div className="mt-[3px] text-[12px] wrap-anywhere text-ink-subtle">
            {candidate.email} · {candidate.phone}
          </div>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-4 border-t border-line pt-4 sm:grid-cols-3">
        {details.map(([label, value]) => (
          <LabeledValue key={label} label={label}>
            {value}
          </LabeledValue>
        ))}
      </dl>
    </Card>
  );
}
