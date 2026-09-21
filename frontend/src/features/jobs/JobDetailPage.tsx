import { Banknote, Building2, Calendar, Clock, MapPin, type LucideIcon } from 'lucide-react';
import { useMemo, useState, type ReactNode } from 'react';
import { Navigate, useParams } from 'react-router';
import { BackButton } from '@/components/ui/BackButton';
import { Badge } from '@/components/ui/Badge';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { formatSalaryRange } from '@/lib/format';
import { candidates as allCandidates } from '@/mocks';
import { paths } from '@/routes/paths';
import { CandidatesTable } from './components/CandidatesTable';
import { CvUploadCard } from './components/CvUploadCard';
import { JobStats } from './components/JobStats';
import { SCREENING_STATUS_FILTERS } from './constants';
import { useJobs } from './useJobs';

type ScreeningFilter = (typeof SCREENING_STATUS_FILTERS)[number];

function MetaItem({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <span className="flex items-center gap-1">
      <Icon size={13} strokeWidth={1.75} /> {children}
    </span>
  );
}

export function JobDetailPage() {
  const { jobId } = useParams();
  const { getJob } = useJobs();
  const [filter, setFilter] = useState<ScreeningFilter>('All');

  const job = getJob(jobId);

  const candidates = useMemo(
    () => allCandidates.filter((candidate) => candidate.jobId === jobId),
    [jobId],
  );
  const visibleCandidates = useMemo(
    () =>
      candidates.filter((candidate) => filter === 'All' || candidate.screeningStatus === filter),
    [candidates, filter],
  );

  if (!job) return <Navigate to={paths.jobs} replace />;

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
      <CvUploadCard />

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
