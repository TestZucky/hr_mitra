import { Card } from '@/components/ui/Card';
import { formatSalaryRange } from '@/lib/format';
import type { Job } from '@/types';

export function RoleSummaryCard({ job }: { job: Job }) {
  const summary = [
    job.location,
    `${formatSalaryRange(job.salaryMinLpa, job.salaryMaxLpa)} LPA`,
    job.experience,
  ]
    .filter(Boolean)
    .join(' · ');

  return (
    <Card className="bg-surface-muted p-4">
      <h2 className="mb-2.5 text-[12px] font-medium text-ink-muted">Role</h2>
      <div className="mb-1 text-[13px] font-medium text-ink">{job.title}</div>
      <div className="text-[12px] text-ink-muted">{summary}</div>
    </Card>
  );
}
