import { Archive, ChevronRight, MapPin, Plus, Rocket, Search, TriangleAlert } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Input } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { formatSalaryRange } from '@/lib/format';
import { paths } from '@/routes/paths';
import { LaunchToast } from './components/LaunchToast';
import { JOB_STATUS_BY_FILTER, JOB_STATUS_FILTERS, type JobStatusFilter } from './constants';
import { useJobCount } from './useJobCount';
import { useJobList } from './useJobList';

// No "Candidates" column: nothing counts them until applications exist (T14.2),
// and a column reading 0 against every opening is worse than no column.
const HEADERS = ['Job title', 'Department', 'Location', 'Salary (LPA)', 'Status', ''];

export function JobsPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { report } = useJobCount();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<JobStatusFilter>('All');
  // Handed over by `CreateJobPage` through the navigation, so the celebration
  // plays on the screen the new opening actually appears on rather than on the
  // form that is about to be replaced.
  const [launched, setLaunched] = useState<string | null>(
    () => (location.state as { launched?: string } | null)?.launched ?? null,
  );

  // Searching and filtering are the server's, so the page never holds a
  // half-filtered list — and so "load more" pages through the same question
  // the rows on screen answered.
  const { jobs, status, error, hasMore, isLoadingMore, loadMore, retry } = useJobList(
    search,
    JOB_STATUS_BY_FILTER[statusFilter],
  );

  // A filter narrowing to nothing and having nothing at all are different
  // situations, and only one of them is solved by creating a job.
  const isFiltered = search.trim() !== '' || statusFilter !== 'All';
  const isFirstRun = status === 'ready' && jobs.length === 0 && !isFiltered;

  // The shell needs to know whether Candidates leads anywhere, and this page
  // has just found out for free. Only from an unfiltered list: an empty page
  // under a filter says nothing about whether the account has openings.
  useEffect(() => {
    if (status === 'ready' && !isFiltered) report(jobs.length > 0);
  }, [status, isFiltered, jobs.length, report]);

  return (
    <div className="p-4 sm:p-6 lg:p-10">
      {launched && <LaunchToast title={launched} onDone={() => setLaunched(null)} />}

      <PageHeader
        title="Jobs"
        subtitle="Every opening you have created"
        action={
          // Not offered twice. On a first run the empty state below is the
          // call to action and carries the button; a second one up here would
          // be the same button, said louder, on the emptiest screen in the app.
          isFirstRun ? undefined : (
            <div className="flex items-center gap-2">
              {/* Quiet, and beside the primary action rather than in the nav:
                  the archive is somewhere an HR goes occasionally, to undo
                  something, and a permanent menu entry for it would weigh as
                  much as Jobs itself. */}
              <Link to={paths.archivedJobs} className={buttonStyles({ variant: 'quiet' })}>
                <Archive size={15} strokeWidth={1.75} /> Archived
              </Link>
              <Link to={paths.createJob} className={buttonStyles()}>
                <Plus size={15} strokeWidth={2} /> Create opening
              </Link>
            </div>
          )
        }
      />

      {isFirstRun ? (
        <Card className="mt-2">
          <EmptyState
            size="lg"
            icon={Rocket}
            title="Post your first opening"
            subtitle="Tell us what you are hiring for, then drop in the CVs. Every one of them gets read against the requirements and comes back with a decision you can see the reasoning for."
            action={
              <Link to={paths.createJob} className={buttonStyles({ size: 'md' })}>
                <Plus size={15} strokeWidth={2} /> Create your first opening
              </Link>
            }
          />
        </Card>
      ) : (
        <>
          <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="relative sm:w-[280px] sm:shrink-0">
              <Search
                size={15}
                strokeWidth={1.75}
                aria-hidden
                className="absolute top-1/2 left-3 -translate-y-1/2 text-ink-subtle"
              />
              <Input
                aria-label="Search jobs"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search jobs…"
                className="pl-9"
              />
            </div>
            <FilterTabs
              label="Filter jobs by status"
              options={JOB_STATUS_FILTERS}
              value={statusFilter}
              onChange={setStatusFilter}
            />
          </div>

          <Table headers={HEADERS}>
            {status === 'loading' && (
              <TableMessageRow colSpan={HEADERS.length}>
                <div className="p-14 text-center text-[14px] text-ink-muted">Loading openings…</div>
              </TableMessageRow>
            )}

            {status === 'error' && (
              <TableMessageRow colSpan={HEADERS.length}>
                <EmptyState
                  icon={TriangleAlert}
                  title="Could not load your openings"
                  subtitle={error?.message ?? ''}
                  action={
                    <div className="text-center">
                      <Button variant="ghost" onClick={retry}>
                        Try again
                      </Button>
                      {/* The one thing support will ask for, and the only
                          place a person can read it. */}
                      {error?.traceId && (
                        <div className="mt-3 text-[11px] text-ink-faint">
                          Reference: <span className="font-mono">{error.traceId}</span>
                        </div>
                      )}
                    </div>
                  }
                />
              </TableMessageRow>
            )}

            {status === 'ready' && jobs.length === 0 && (
              <TableMessageRow colSpan={HEADERS.length}>
                <EmptyState
                  icon={Search}
                  title="No openings match"
                  subtitle="Try a different search, or clear the status filter."
                />
              </TableMessageRow>
            )}

            {jobs.map((job) => (
              <TableRow key={job.id} onActivate={() => navigate(paths.jobDetail(job.id))}>
                <TableCell className="font-medium max-md:pr-8">{job.title}</TableCell>
                <TableCell label="Department" className="text-ink-muted">
                  {job.department ?? '—'}
                </TableCell>
                <TableCell label="Location" className="text-ink-muted">
                  {job.location ? (
                    <span className="flex items-center gap-1.5">
                      <MapPin size={13} strokeWidth={1.75} aria-hidden /> {job.location}
                    </span>
                  ) : (
                    '—'
                  )}
                </TableCell>
                <TableCell label="Salary (LPA)" className="text-ink-muted tabular-nums">
                  {formatSalaryRange(job.salaryMinLpa, job.salaryMaxLpa)}
                </TableCell>
                <TableCell label="Status">
                  <Badge status={job.status} />
                </TableCell>
                <TableCell className="text-ink-subtle max-md:absolute max-md:top-4 max-md:right-4">
                  <ChevronRight size={16} strokeWidth={1.75} className="ml-auto" />
                </TableCell>
              </TableRow>
            ))}
          </Table>

          {hasMore && (
            <div className="mt-5 flex justify-center">
              <Button variant="ghost" onClick={loadMore} disabled={isLoadingMore}>
                {isLoadingMore ? 'Loading…' : 'Load more'}
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
