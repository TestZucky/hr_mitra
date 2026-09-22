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
    <div className="max-w-[900px] p-4 sm:p-6 lg:p-8">
      <div className="mb-6 flex items-center gap-2">
        <BackButton to={jobPath} label={`Back to ${job.title}`} />
        <nav
          aria-label="Breadcrumb"
          className="flex min-w-0 items-center text-[13px] whitespace-nowrap text-ink-muted"
        >
          <Link
            to={paths.jobs}
            className="text-ink-subtle hover:text-ink-muted touch:-mx-[7px] touch:px-[7px] touch:py-3"
          >
            Jobs
          </Link>
          <span aria-hidden="true" className="whitespace-pre">
            {' / '}
          </span>
          <Link
            to={jobPath}
            className="min-w-12 shrink-[99] truncate text-ink-subtle hover:text-ink-muted touch:py-3"
          >
            {job.title}
          </Link>
          <span aria-hidden="true" className="whitespace-pre">
            {' / '}
          </span>
          <span aria-current="page" className="truncate text-ink">
            {candidate.name}
          </span>
        </nav>
      </div>

      {/*
        Source order is the single-column order: the decision and call panels
        sit right under the profile. From `lg` they move to a second column that
        spans every row; the trailing 1fr row absorbs any extra height so the
        left cards never spread apart.
      */}
      <div className="grid grid-cols-1 gap-x-5 lg:grid-cols-[1fr_320px] lg:grid-rows-[auto_auto_auto_1fr]">
        <CandidateProfileCard candidate={candidate} job={job} status={status} />
        <div className="max-lg:mb-4 lg:col-start-2 lg:row-span-4 lg:row-start-1">
          <DecisionPanel status={status} onChange={setStatus} />
          <PhoneScreenPanel call={call} />
          <RoleSummaryCard job={job} />
        </div>
        <ScreeningSummaryCard screening={candidate.screening} />
        <ResumeCard candidateName={candidate.name} />
      </div>
    </div>
  );
}
