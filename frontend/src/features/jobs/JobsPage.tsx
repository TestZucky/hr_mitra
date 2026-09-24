import { Archive, ChevronRight, MapPin, Plus, Search, TriangleAlert } from 'lucide-react';
import { useCallback, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { EmptyState } from '@/components/ui/EmptyState';
import { Input } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { paths } from '@/routes/paths';
import { FirstRun } from './components/FirstRun';
import { UploadPanel } from './components/UploadPanel';
import { useJobList } from './useJobList';
import { useUploadTargets } from './useUploadTargets';

// No "Candidates" column: nothing counts them until applications exist (T14.2),
// and a column reading 0 against every opening is worse than no column.
//
// **No salary either, now that the list shares the screen with the upload
// panel.** It is on the opening itself, and it is the one column nobody scans a
// list of their own openings for — they know what they are paying.
const HEADERS = ['Job title', 'Department', 'Location', 'Status', ''];

export function JobsPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');

  // Searching and filtering are the server's, so the page never holds a
  // half-filtered list — and so "load more" pages through the same question
  // the rows on screen answered.
  const { jobs, status, error, hasMore, isLoadingMore, loadMore, retry } = useJobList(search);
  // The upload's own list, not this page's: a search that narrows what is on
  // screen must not narrow where a CV can be sent.
  const targets = useUploadTargets();
  const refreshTargets = targets.refresh;

  // An opening created on the first-run screen is news to **both** lists. The
  // upload panel kept its own answer from before the opening existed, so it
  // said "Nowhere to send CVs yet" with the new opening in the table below it.
  const handleCreated = useCallback(() => {
    retry();
    refreshTargets();
  }, [retry, refreshTargets]);

  // A search narrowing to nothing and having nothing at all are different
  // situations, and only one of them is solved by creating a job.
  const isFiltered = search.trim() !== '';
  const isFirstRun = status === 'ready' && jobs.length === 0 && !isFiltered;

  return (
    <div className="p-4 sm:p-6 lg:p-10">
      {/* No page header on a first run: `FirstRun` is a screen with its own,
          not a hole in this list, and "Jobs / Every opening you have created"
          above an account with none is a caption on an empty box. */}
      {!isFirstRun && (
        <PageHeader
          title="Jobs"
          subtitle="Every opening you have created"
          action={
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
          }
        />
      )}

      {isFirstRun ? (
        // Asked again rather than navigated to: this screen is `/jobs`, so
        // there is nowhere for it to go.
        <>
          <ArchivedNote />
          <FirstRun onCreated={handleCreated} />
        </>
      ) : (
        /* **The upload first, the list under it.** Sending CVs is the thing an
           HR does most often and it used to be four clicks down — open the
           list, find the opening, click in, scroll past the requirements. It
           was beside the list for a while, which was better and still made the
           first thing on the screen the thing you do least: an opening is
           created once and then fed CVs for weeks. So it leads, and the list
           of openings is the reference underneath it. */
        <>
          <UploadPanel targets={targets} />

          <div className="mt-8 min-w-0">
            <div className="relative mb-4 sm:w-[280px]">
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

            <Table headers={HEADERS}>
              {status === 'loading' && (
                <TableMessageRow colSpan={HEADERS.length}>
                  <div className="p-14 text-center text-[14px] text-ink-muted">
                    Loading openings…
                  </div>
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
                    subtitle="Try a different search, or clear it to see all of them."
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
          </div>
        </>
      )}
    </div>
  );
}

/**
 * The way to the archive from a screen with no header to carry it.
 *
 * Archiving the last opening lands an HR here, and without this the openings
 * they just put away — and every CV sent to them — are nowhere to be found.
 * Nothing at all on an account that has never archived one: a link to an empty
 * archive is noise on the screen somebody meets first.
 */
function ArchivedNote() {
  const { jobs } = useJobList('', true);
  if (jobs.length === 0) return null;

  return (
    <div className="mx-auto mb-5 flex max-w-[980px] justify-end">
      <Link to={paths.archivedJobs} className={buttonStyles({ variant: 'quiet' })}>
        <Archive size={15} strokeWidth={1.75} /> Archived openings
      </Link>
    </div>
  );
}
