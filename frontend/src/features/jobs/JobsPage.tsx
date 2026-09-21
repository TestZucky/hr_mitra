import { ChevronRight, MapPin, Plus, Search } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { Badge } from '@/components/ui/Badge';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Input } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { formatSalaryRange } from '@/lib/format';
import { paths } from '@/routes/paths';
import { JOB_STATUS_BY_FILTER, JOB_STATUS_FILTERS, type JobStatusFilter } from './constants';
import { useJobs } from './useJobs';

// No "Candidates" column: nothing counts them until applications exist (T14.2),
// and a column reading 0 against every opening is worse than no column.
const HEADERS = ['Job title', 'Department', 'Location', 'Salary (LPA)', 'Status', ''];

export function JobsPage() {
  const { jobs } = useJobs();
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<JobStatusFilter>('All');

  // Filtered here only until T09a.3b, where the server does it — which is what
  // makes search and pagination agree with each other.
  const filteredJobs = useMemo(() => {
    const query = search.trim().toLowerCase();
    const status = JOB_STATUS_BY_FILTER[statusFilter];
    return jobs.filter((job) => {
      const matchesSearch =
        job.title.toLowerCase().includes(query) ||
        (job.location?.toLowerCase().includes(query) ?? false);
      return matchesSearch && (status === undefined || job.status === status);
    });
  }, [jobs, search, statusFilter]);

  const openCount = jobs.filter((job) => job.status === 'OPEN').length;

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <PageHeader
        title="Jobs"
        subtitle={`${openCount} open ${openCount === 1 ? 'opening' : 'openings'}`}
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
        {filteredJobs.length === 0 && (
          <TableMessageRow colSpan={HEADERS.length}>
            <div className="p-12 text-center text-[14px] text-ink-muted">No jobs found.</div>
          </TableMessageRow>
        )}
        {filteredJobs.map((job) => (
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
    </div>
  );
}
