import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { LabeledValue } from '@/components/ui/LabeledValue';
import { ScorePill } from '@/components/ui/ScorePill';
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
    <Card className="mb-4 p-6">
      <div className="mb-5 flex items-start gap-4">
        <Avatar name={candidate.name} size="lg" />
        <div className="flex-1">
          <div className="mb-1 flex items-center gap-2.5">
            <h1 className="text-[17px] font-semibold text-ink">{candidate.name}</h1>
            <Badge status={status} />
            {candidate.score !== null && <ScorePill score={candidate.score} />}
          </div>
          <div className="text-[13px] text-ink-muted">
            {candidate.currentRole} · {candidate.currentCompany}
          </div>
          <div className="mt-[3px] text-[12px] text-ink-subtle">
            {candidate.email} · {candidate.phone}
          </div>
        </div>
      </div>

      <dl className="grid grid-cols-3 gap-4 border-t border-line pt-4">
        {details.map(([label, value]) => (
          <LabeledValue key={label} label={label}>
            {value}
          </LabeledValue>
        ))}
      </dl>
    </Card>
  );
}
