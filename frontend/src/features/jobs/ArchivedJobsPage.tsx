import { Archive, ChevronRight, RotateCcw, Search, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/EmptyState';
import { Input } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { ApiError } from '@/lib/api';
import { formatDate } from '@/lib/format';
import { paths } from '@/routes/paths';
import { restoreJob } from './api';
import { useJobList } from './useJobList';

/**
 * The openings the HR has put away.
 *
 * **Its own page rather than a fifth status tab**, because archiving is not a
 * status: a draft, an open and a closed opening can all be archived, and the
 * status filters would then be asking two questions at once. It is also the
 * page that makes "delete this job" honest — everything the archive holds is
 * one click from being back, which is exactly what the confirmation on the job
 * itself promises.
 */
const HEADERS = ['Job title', 'Department', 'Archived', '', ''];

export function ArchivedJobsPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  // Which row is being restored, so only that button goes quiet — a page-wide
  // busy flag would disable every other row over one request.
  const [restoring, setRestoring] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  const { jobs, status, error, hasMore, isLoadingMore, loadMore, retry } = useJobList(
    search,
    undefined,
    true,
  );

  const restore = async (jobId: string) => {
    setRestoring(jobId);
    setFailed(null);
    try {
      await restoreJob(jobId);
      // Straight to the opening: somebody who restores one is going to work on
      // it, and leaving them on a list it has just left is a second click to
      // find it again.
      navigate(paths.jobDetail(jobId));
    } catch (cause: unknown) {
      setFailed(
        cause instanceof ApiError ? cause.message : 'Could not restore this opening. Try again.',
      );
      setRestoring(null);
    }
  };

  return (
    <div className="p-4 sm:p-6 lg:p-10">
      <PageHeader
        title="Archived"
        subtitle="Openings you have put away. Every CV sent to them is still here — restore one and it comes back exactly as it was."
        backTo={paths.jobs}
      />

      {jobs.length > 0 && (
        <div className="relative mb-5 sm:w-[280px]">
          <Search
            size={15}
            strokeWidth={1.75}
            aria-hidden
            className="absolute top-1/2 left-3 -translate-y-1/2 text-ink-subtle"
          />
          <Input
            aria-label="Search archived jobs"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search archived…"
            className="pl-9"
          />
        </div>
      )}

      {failed && (
        <p role="alert" className="mb-4 text-[13px] text-reject">
          {failed}
        </p>
      )}

      <Table headers={HEADERS}>
        {status === 'loading' && (
          <TableMessageRow colSpan={HEADERS.length}>
            <div className="p-14 text-center text-[14px] text-ink-muted">Loading the archive…</div>
          </TableMessageRow>
        )}

        {status === 'error' && (
          <TableMessageRow colSpan={HEADERS.length}>
            <EmptyState
              icon={TriangleAlert}
              title="Could not load the archive"
              subtitle={error?.message ?? ''}
              action={
                <Button variant="ghost" onClick={retry}>
                  Try again
                </Button>
              }
            />
          </TableMessageRow>
        )}

        {status === 'ready' && jobs.length === 0 && (
          <TableMessageRow colSpan={HEADERS.length}>
            <EmptyState
              icon={Archive}
              title={search.trim() ? 'No archived openings match' : 'Nothing archived'}
              subtitle={
                search.trim()
                  ? 'Try a different search.'
                  : 'Openings you archive land here, with their candidates, and can be restored at any time.'
              }
            />
          </TableMessageRow>
        )}

        {jobs.map((job) => (
          <TableRow key={job.id} onActivate={() => navigate(paths.jobDetail(job.id))}>
            <TableCell className="font-medium max-md:pr-8">{job.title}</TableCell>
            <TableCell label="Department" className="text-ink-muted">
              {job.department ?? '—'}
            </TableCell>
            <TableCell label="Archived" className="text-ink-muted">
              {/* Written by the server the moment it was archived, so this is
                  never null on a row in this list. */}
              {job.archivedAt ? formatDate(job.archivedAt) : '—'}
            </TableCell>
            <TableCell>
              <Button
                variant="ghost"
                size="sm"
                disabled={restoring === job.id}
                // The row opens the opening; this button does something else,
                // so it must not do both.
                onClick={(event) => {
                  event.stopPropagation();
                  void restore(job.id);
                }}
              >
                <RotateCcw size={13} strokeWidth={1.75} aria-hidden />
                {restoring === job.id ? 'Restoring…' : 'Restore'}
              </Button>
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
    </div>
  );
}
