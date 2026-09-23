import {
  Banknote,
  Building2,
  Calendar,
  Clock,
  Loader,
  MapPin,
  Search,
  SearchX,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react';
import { type ReactNode } from 'react';
import { Link, useParams, useSearchParams } from 'react-router';
import { BackButton } from '@/components/ui/BackButton';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { EmptyState } from '@/components/ui/EmptyState';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Input, Select } from '@/components/ui/FormControls';
import { cn } from '@/lib/cn';
import { formatSalaryRange } from '@/lib/format';
import { paths } from '@/routes/paths';
import type { ApplicationStatus } from '@/types';
import { CandidatesTable } from './components/CandidatesTable';
import { CvUploadCard } from './components/CvUploadCard';
import { JobStats } from './components/JobStats';
import { RequirementsCard } from './components/RequirementsCard';
import {
  APPLICATION_SORTS,
  APPLICATION_STATUS_FILTERS,
  NARROWING_BY_FILTER,
  SCREENING_STATUS_FILTERS,
  type ScreeningFilter,
} from './constants';
import { useApplicationStats } from './useApplicationStats';
import { useApplications, type ApplicationsState } from './useApplications';
import { useJob } from './useJob';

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
    <div className="p-4 sm:p-6 lg:p-10">
      <div className="mb-6 flex items-start gap-3">
        <BackButton to={paths.jobs} label="Back to jobs" className="mt-0.5" />
      </div>
      {children}
    </div>
  );
}

/**
 * The filters live in the URL, so a refresh keeps them (T20.2) — and so a
 * filtered list is a link somebody can send to themselves. Anything unknown in
 * the address is ignored rather than trusted: the server validates what it is
 * given, and a hand-edited parameter should leave the page working.
 */
function useFilterParams() {
  const [params, setParams] = useSearchParams();

  const decision = SCREENING_STATUS_FILTERS.find((option) => option === params.get('decision'));
  const status = params.get('status') ?? '';
  const sort = params.get('sort') === 'oldest' ? 'oldest' : 'newest';

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    // Replace, not push: filtering is not a place in history, and a back button
    // that walks a person keystroke by keystroke out of a search is worse than
    // one that leaves the page.
    setParams(next, { replace: true });
  };

  return {
    decision: decision ?? ('All' as ScreeningFilter),
    status: status in APPLICATION_STATUS_FILTERS ? status : '',
    search: params.get('q') ?? '',
    sort: sort as keyof typeof APPLICATION_SORTS,
    set,
  };
}

export function JobDetailPage() {
  const { jobId = '' } = useParams();
  const filters = useFilterParams();
  const { job, status, error, isMissing, retry } = useJob(jobId);
  const applications = useApplications(jobId, {
    decision: NARROWING_BY_FILTER[filters.decision],
    status: (filters.status || undefined) as ApplicationStatus | undefined,
    search: filters.search,
    sort: filters.sort,
  });
  const stats = useApplicationStats(jobId, applications.revision);

  const isFiltered =
    filters.decision !== 'All' || filters.status !== '' || filters.search.trim() !== '';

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
    <div className="p-4 sm:p-6 lg:p-10">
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

      <JobStats stats={stats} />
      {/* Above the upload on purpose: this list is what every CV is screened
          against, so it is the thing to check before sending any (T13.3). */}
      <RequirementsCard jobId={job.id} jobStatus={job.status} />
      {/* The upload tells the list when CVs have landed, rather than the list
          finding out on its next poll — the rows should appear as the card
          says they were added, not four seconds later. */}
      <CvUploadCard jobId={job.id} jobStatus={job.status} onUploaded={applications.refresh} />

      {/* Every control writes to the address bar and nothing else: the list is
          the server's answer to what is in it, so there is no second copy of
          the filter state to keep in step. */}
      <div className="mb-3 flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <FilterTabs
            label="Filter candidates by screening decision"
            options={SCREENING_STATUS_FILTERS}
            value={filters.decision}
            onChange={(value) => filters.set('decision', value === 'All' ? '' : value)}
            size="sm"
          />
          <div className="relative min-w-[180px] flex-1 sm:max-w-[280px]">
            <Search
              size={14}
              strokeWidth={1.75}
              className="absolute top-1/2 left-2.5 -translate-y-1/2 text-ink-subtle"
            />
            <Input
              aria-label="Search candidates by name or skill"
              value={filters.search}
              onChange={(event) => filters.set('q', event.target.value)}
              placeholder="Name or skill…"
              className="pl-8"
            />
          </div>
          <Select
            aria-label="Filter candidates by status"
            className="sm:w-auto"
            value={filters.status}
            onChange={(event) => filters.set('status', event.target.value)}
          >
            {Object.entries(APPLICATION_STATUS_FILTERS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Sort candidates"
            className="sm:w-auto"
            value={filters.sort}
            onChange={(event) => filters.set('sort', event.target.value)}
          >
            {Object.entries(APPLICATION_SORTS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </div>
        <ListNote applications={applications} />
      </div>

      <CandidatesTable applications={applications.applications} isFiltered={isFiltered} />

      {applications.hasMore && (
        <div className="mt-4 flex justify-center">
          <Button
            variant="ghost"
            onClick={applications.loadMore}
            disabled={applications.isLoadingMore}
          >
            {applications.isLoadingMore ? 'Loading…' : 'Load more candidates'}
          </Button>
        </div>
      )}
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
