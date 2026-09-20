import { useState } from 'react';
import { Link, Navigate, useParams } from 'react-router';
import { BackButton } from '@/components/ui/BackButton';
import { useJobs } from '@/features/jobs/useJobs';
import { calls, candidates } from '@/mocks';
import { paths } from '@/routes/paths';
import type { Candidate, Job, ScreeningStatus } from '@/types';
import { CandidateProfileCard } from './components/CandidateProfileCard';
import { DecisionPanel } from './components/DecisionPanel';
import { PhoneScreenPanel } from './components/PhoneScreenPanel';
import { ResumeCard } from './components/ResumeCard';
import { RoleSummaryCard } from './components/RoleSummaryCard';
import { ScreeningSummaryCard } from './components/ScreeningSummaryCard';

export function CandidateDetailPage() {
  const { jobId, candidateId } = useParams();
  const { getJob } = useJobs();

  const job = getJob(jobId);
  const candidate = candidates.find((item) => item.id === candidateId && item.jobId === jobId);

  if (!job || !candidate) return <Navigate to={paths.jobs} replace />;

  // Keyed so per-candidate state resets when navigating between candidates.
  return <CandidateDetail key={candidate.id} candidate={candidate} job={job} />;
}

function CandidateDetail({ candidate, job }: { candidate: Candidate; job: Job }) {
  const [status, setStatus] = useState<ScreeningStatus>(candidate.screeningStatus);
  const call = calls.find((item) => item.candidateId === candidate.id);
  const jobPath = paths.jobDetail(job.id);

  return (
    <div className="max-w-[900px] p-8">
      <div className="mb-6 flex items-center gap-2">
        <BackButton to={jobPath} label={`Back to ${job.title}`} />
        <nav aria-label="Breadcrumb" className="text-[13px] text-ink-muted">
          <Link to={paths.jobs} className="text-ink-subtle hover:text-ink-muted">
            Jobs
          </Link>
          {' / '}
          <Link to={jobPath} className="text-ink-subtle hover:text-ink-muted">
            {job.title}
          </Link>
          {' / '}
          <span aria-current="page" className="text-ink">
            {candidate.name}
          </span>
        </nav>
      </div>

      <div className="grid grid-cols-[1fr_320px] gap-5">
        <div>
          <CandidateProfileCard candidate={candidate} job={job} status={status} />
          <ScreeningSummaryCard candidate={candidate} />
          <ResumeCard candidateName={candidate.name} />
        </div>
        <div>
          <DecisionPanel status={status} onChange={setStatus} />
          <PhoneScreenPanel call={call} />
          <RoleSummaryCard job={job} />
        </div>
      </div>
    </div>
  );
}
