import { Briefcase, ChevronRight, MapPin, Plus, Search, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { EmptyState } from '@/components/ui/EmptyState';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Input } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { formatSalaryRange } from '@/lib/format';
import { paths } from '@/routes/paths';
import { JOB_STATUS_BY_FILTER, JOB_STATUS_FILTERS, type JobStatusFilter } from './constants';
import { useJobList } from './useJobList';

// No "Candidates" column: nothing counts them until applications exist (T14.2),
// and a column reading 0 against every opening is worse than no column.
const HEADERS = ['Job title', 'Department', 'Location', 'Salary (LPA)', 'Status', ''];

export function JobsPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<JobStatusFilter>('All');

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

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <PageHeader
        title="Jobs"
        subtitle="Every opening you have created"
        action={
          <Link
            to={paths.createJob}
            className={buttonStyles({ className: 'max-sm:justify-center' })}
          >
            <Plus size={15} strokeWidth={2} /> Create Opening
          </Link>
        }
      />

      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative sm:w-[260px] sm:shrink-0">
          <Search
            size={14}
            strokeWidth={1.75}
            className="absolute top-1/2 left-2.5 -translate-y-1/2 text-ink-subtle"
          />
          <Input
            aria-label="Search jobs"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search jobs…"
            className="pl-8"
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
            <div className="p-12 text-center text-[14px] text-ink-muted">Loading openings…</div>
          </TableMessageRow>
        )}

        {status === 'error' && (
          <TableMessageRow colSpan={HEADERS.length}>
            <div className="px-6 py-[52px] text-center">
              <TriangleAlert size={28} strokeWidth={1.25} className="mx-auto mb-3 text-ink-faint" />
              <div className="mb-1 text-[14px] font-medium text-ink-muted">
                Could not load your openings
              </div>
              <div className="mx-auto mb-4 max-w-[320px] text-[13px] text-ink-subtle">
                {error?.message}
              </div>
              <Button variant="ghost" onClick={retry}>
                Try again
              </Button>
              {/* The one thing support will ask for, and the only place a
                  person can read it. */}
              {error?.traceId && (
                <div className="mt-3 text-[11px] text-ink-faint">
                  Reference: <span className="font-mono">{error.traceId}</span>
                </div>
              )}
            </div>
          </TableMessageRow>
        )}

        {status === 'ready' && jobs.length === 0 && (
          <TableMessageRow colSpan={HEADERS.length}>
            {isFiltered ? (
              <EmptyState
                icon={Search}
                title="No openings match"
                subtitle="Try a different search, or clear the status filter."
              />
            ) : (
              <EmptyState
                icon={Briefcase}
                title="No openings yet"
                subtitle="Create your first opening and start screening candidates."
              />
            )}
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
                <span className="flex items-center gap-1">
                  <MapPin size={12} strokeWidth={1.75} /> {job.location}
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
            <TableCell className="text-ink-subtle max-md:absolute max-md:top-3 max-md:right-4">
              <ChevronRight size={15} strokeWidth={1.75} className="ml-auto" />
            </TableCell>
          </TableRow>
        ))}
      </Table>

      {hasMore && (
        <div className="mt-4 flex justify-center">
          <Button variant="ghost" onClick={loadMore} disabled={isLoadingMore}>
            {isLoadingMore ? 'Loading…' : 'Load more'}
          </Button>
        </div>
      )}
    </div>
  );
}
