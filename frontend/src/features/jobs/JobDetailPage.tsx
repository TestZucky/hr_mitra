import {
  Banknote,
  Building2,
  Calendar,
  Clock,
  Loader,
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
import { cn } from '@/lib/cn';
import { formatSalaryRange } from '@/lib/format';
import { paths } from '@/routes/paths';
import { CandidatesTable } from './components/CandidatesTable';
import { CvUploadCard } from './components/CvUploadCard';
import { JobStats } from './components/JobStats';
import { RequirementsCard } from './components/RequirementsCard';
import { SCREENING_STATUS_FILTERS } from './constants';
import { useApplications, type ApplicationsState } from './useApplications';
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
  const applications = useApplications(jobId);

  // "Pending" is every CV without a decision — waiting, being screened, or one
  // that could not be read. The rows say which; the filter only has to separate
  // "decided" from "not yet".
  const visible = useMemo(
    () =>
      applications.applications.filter((application) =>
        filter === 'All'
          ? true
          : filter === 'Pending'
            ? application.decision === null
            : application.decision === filter,
      ),
    [applications.applications, filter],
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

      <JobStats applications={applications.applications} />
      {/* Above the upload on purpose: this list is what every CV is screened
          against, so it is the thing to check before sending any (T13.3). */}
      <RequirementsCard jobId={job.id} jobStatus={job.status} />
      {/* The upload tells the list when CVs have landed, rather than the list
          finding out on its next poll — the rows should appear as the card
          says they were added, not four seconds later. */}
      <CvUploadCard jobId={job.id} jobStatus={job.status} onUploaded={applications.refresh} />

      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <FilterTabs
          label="Filter candidates by screening status"
          options={SCREENING_STATUS_FILTERS}
          value={filter}
          onChange={setFilter}
          size="sm"
        />
        <ListNote applications={applications} />
      </div>
      <CandidatesTable applications={visible} />
    </div>
  );
}

/**
 * What the list is doing, beside the filters.
 *
 * Four different things, and they are not the same sentence: CVs are being
 * watched, the watching gave up, a poll failed, or there are more rows than one
 * page holds. Silence would be wrong for all four — the first because a still
 * list looks finished, and the rest because the HR would be reading something
 * out of date without knowing it.
 */
function ListNote({ applications }: { applications: ApplicationsState }) {
  if (applications.status === 'error') {
    return (
      <Note tone="warning">
        {applications.error?.message ?? 'Could not refresh the list.'}{' '}
        <RefreshLink onClick={applications.refresh} />
      </Note>
    );
  }
  if (applications.watching) {
    return (
      <Note>
        <Loader size={12} strokeWidth={2} className="inline animate-spin" /> Screening in progress —
        this updates itself.
      </Note>
    );
  }
  if (applications.gaveUp) {
    return (
      <Note>
        Still waiting on some CVs. <RefreshLink onClick={applications.refresh} />
      </Note>
    );
  }
  if (applications.hasMore) {
    return <Note>Showing the most recent CVs on this opening.</Note>;
  }
  return null;
}

function Note({ children, tone = 'muted' }: { children: ReactNode; tone?: 'muted' | 'warning' }) {
  return (
    <p
      className={cn(
        'flex items-center gap-1.5 text-[12px]',
        tone === 'warning' ? 'text-review' : 'text-ink-muted',
      )}
      role="status"
    >
      {children}
    </p>
  );
}

function RefreshLink({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="cursor-pointer underline underline-offset-2">
      Refresh
    </button>
  );
}
