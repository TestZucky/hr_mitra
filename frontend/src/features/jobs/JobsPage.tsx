import { ChevronRight, MapPin, Plus, Search, Users } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { Badge } from '@/components/ui/Badge';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Input } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { formatSalaryRange } from '@/lib/format';
import { candidates } from '@/mocks';
import { paths } from '@/routes/paths';
import { JOB_STATUS_FILTERS } from './constants';
import { useJobs } from './useJobs';

const HEADERS = ['Job title', 'Department', 'Location', 'Salary (LPA)', 'Candidates', 'Status', ''];

type StatusFilter = (typeof JOB_STATUS_FILTERS)[number];

export function JobsPage() {
  const { jobs } = useJobs();
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('All');

  const filteredJobs = useMemo(() => {
    const query = search.trim().toLowerCase();
    return jobs.filter((job) => {
      const matchesSearch =
        job.title.toLowerCase().includes(query) || job.location.toLowerCase().includes(query);
      const matchesStatus = statusFilter === 'All' || job.status === statusFilter;
      return matchesSearch && matchesStatus;
    });
  }, [jobs, search, statusFilter]);

  const candidateCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const candidate of candidates) {
      counts.set(candidate.jobId, (counts.get(candidate.jobId) ?? 0) + 1);
    }
    return counts;
  }, []);

  const activeCount = jobs.filter((job) => job.status === 'Active').length;

  return (
    <div className="p-4 sm:p-6 lg:p-8">
      <PageHeader
        title="Jobs"
        subtitle={`${activeCount} active openings`}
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
              {job.department}
            </TableCell>
            <TableCell label="Location" className="text-ink-muted">
              <span className="flex items-center gap-1">
                <MapPin size={12} strokeWidth={1.75} /> {job.location}
              </span>
            </TableCell>
            <TableCell label="Salary (LPA)" className="text-ink-muted tabular-nums">
              {formatSalaryRange(job.salaryMin, job.salaryMax)}
            </TableCell>
            <TableCell label="Candidates" className="text-ink-muted">
              <span className="flex items-center gap-1">
                <Users size={12} strokeWidth={1.75} /> {candidateCounts.get(job.id) ?? 0}
              </span>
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
