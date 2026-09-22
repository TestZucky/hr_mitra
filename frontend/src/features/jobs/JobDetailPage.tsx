import {
  Banknote,
  Building2,
  Calendar,
  Clock,
  MapPin,
  SearchX,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react';
import { useMemo, useState, type ReactNode } from 'react';
import { Link, useParams } from 'react-router';
import { BackButton } from '@/components/ui/BackButton';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { EmptyState } from '@/components/ui/EmptyState';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { formatSalaryRange } from '@/lib/format';
import { candidates as allCandidates } from '@/mocks';
import { paths } from '@/routes/paths';
import { CandidatesTable } from './components/CandidatesTable';
import { CvUploadCard } from './components/CvUploadCard';
import { JobStats } from './components/JobStats';
import { RequirementsCard } from './components/RequirementsCard';
import { SCREENING_STATUS_FILTERS } from './constants';
import { useJob } from './useJob';

type ScreeningFilter = (typeof SCREENING_STATUS_FILTERS)[number];

function MetaItem({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <span className="flex items-center gap-1">
      <Icon size={13} strokeWidth={1.75} /> {children}
    </span>
  );
}

/** The page's own chrome, so every state keeps the way back to the list. */
function DetailShell({ children }: { children: ReactNode }) {
  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <div className="mb-6 flex items-start gap-3">
        <BackButton to={paths.jobs} label="Back to jobs" className="mt-0.5" />
      </div>
      {children}
    </div>
  );
}

export function JobDetailPage() {
  const { jobId = '' } = useParams();
  const [filter, setFilter] = useState<ScreeningFilter>('All');
  const { job, status, error, isMissing, retry } = useJob(jobId);

  // Still the fixtures: applications do not exist until T14, so against a real
  // opening these are empty — which is the truthful thing to show for a job
  // nobody has applied to yet.
  const candidates = useMemo(
    () => allCandidates.filter((candidate) => candidate.jobId === jobId),
    [jobId],
  );
  const visibleCandidates = useMemo(
    () =>
      candidates.filter((candidate) => filter === 'All' || candidate.screeningStatus === filter),
    [candidates, filter],
  );

  if (status === 'loading') {
    return (
      <DetailShell>
        <div className="py-12 text-center text-[14px] text-ink-muted">Loading opening…</div>
      </DetailShell>
    );
  }

  // 404 means the job is not the caller's, or never existed — the API answers
  // the same either way, deliberately. Said out loud rather than redirected to
  // the list, which leaves somebody who followed a stale link wondering whether
  // they clicked the wrong thing.
  if (isMissing) {
    return (
      <DetailShell>
        <EmptyState
          icon={SearchX}
          title="That opening is not here"
          subtitle="It may have been deleted, or the link may belong to another account."
        />
        <div className="flex justify-center">
          <Link to={paths.jobs} className={buttonStyles({ variant: 'ghost' })}>
            Back to jobs
          </Link>
        </div>
      </DetailShell>
    );
  }

  if (status === 'error' || job === null) {
    return (
      <DetailShell>
        <EmptyState
          icon={TriangleAlert}
          title="Could not load this opening"
          subtitle={error?.message ?? 'Something went wrong.'}
        />
        <div className="flex justify-center">
          <Button variant="ghost" onClick={retry}>
            Try again
          </Button>
        </div>
        {error?.traceId && (
          <div className="mt-3 text-center text-[11px] text-ink-faint">
            Reference: <span className="font-mono">{error.traceId}</span>
          </div>
        )}
      </DetailShell>
    );
  }

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <header className="mb-6 flex items-start gap-3">
        <BackButton to={paths.jobs} label="Back to jobs" className="mt-0.5" />
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <h1 className="text-[22px] font-semibold tracking-[-0.5px] text-ink">{job.title}</h1>
            <Badge status={job.status} />
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-ink-muted">
            {/* All three were added to `jobs` after rows existed, so an older
                opening genuinely has none — better a shorter line than "null". */}
            {job.department && <MetaItem icon={Building2}>{job.department}</MetaItem>}
            {job.location && <MetaItem icon={MapPin}>{job.location}</MetaItem>}
            <MetaItem icon={Banknote}>
              {formatSalaryRange(job.salaryMinLpa, job.salaryMaxLpa)} LPA
            </MetaItem>
            {job.experience && <MetaItem icon={Clock}>{job.experience}</MetaItem>}
            {job.noticePeriod && <MetaItem icon={Calendar}>{job.noticePeriod} notice</MetaItem>}
          </div>
        </div>
      </header>

      <JobStats candidates={candidates} />
      {/* Above the upload on purpose: this list is what every CV is screened
          against, so it is the thing to check before sending any (T13.3). */}
      <RequirementsCard jobId={job.id} jobStatus={job.status} />
      <CvUploadCard jobId={job.id} jobStatus={job.status} />

      <div className="mb-3">
        <FilterTabs
          label="Filter candidates by screening status"
          options={SCREENING_STATUS_FILTERS}
          value={filter}
          onChange={setFilter}
          size="sm"
        />
      </div>
      <CandidatesTable jobId={job.id} candidates={visibleCandidates} />
    </div>
  );
}
