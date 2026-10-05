import { Plus, Search, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { Input } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { paths } from '@/routes/paths';
import { FirstRun } from './components/FirstRun';
import { JobCard } from './components/JobCard';
import { UploadPanel } from './components/UploadPanel';
import { useJobList } from './useJobList';
import { useJobsStats } from './useJobsStats';
import { useUploadTargets } from './useUploadTargets';

export function JobsPage() {
  const [search, setSearch] = useState('');

  // Searching and filtering are the server's, so the page never holds a
  // half-filtered list, and so "load more" pages through the same question
  // the rows on screen answered.
  const { jobs, status, error, hasMore, isLoadingMore, loadMore, retry } = useJobList(search);
  // Bumped each time a batch lands from the upload card, so the cards watch
  // their counts move while the worker places those CVs.
  const [batches, setBatches] = useState(0);
  // Each card's counts and bars. Drafts are skipped: they take no CVs.
  const stats = useJobsStats(
    jobs.filter((job) => job.status !== 'DRAFT').map((job) => job.id),
    batches,
  );
  // The upload's own list, not this page's: a search that narrows what is on
  // screen must not narrow where a CV can be sent.
  const targets = useUploadTargets();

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
          subtitle="Manage your openings and track how screening is going"
          action={
            <Link to={paths.createJob} className={buttonStyles()}>
              <Plus size={15} strokeWidth={2} /> Create opening
            </Link>
          }
        />
      )}

      {isFirstRun ? (
        <FirstRun />
      ) : (
        /* **The list in two thirds, the upload in the last one.** Sending CVs
           is the thing an HR does most often, so it is on this screen rather
           than four clicks down, and it is the same card an opening's own page
           shows. First in the markup, so a phone leads with it; from `lg` the
           grid moves it to the right-hand column and keeps it in view while
           the list scrolls. */
        <div className="grid items-start gap-6 lg:grid-cols-3 xl:gap-8">
          <aside className="min-w-0 lg:sticky lg:top-20 lg:col-start-3 lg:row-start-1">
            <UploadPanel
              targets={targets}
              onUploaded={() => setBatches((previous) => previous + 1)}
            />
          </aside>

          <div className="min-w-0 lg:col-span-2 lg:col-start-1 lg:row-start-1">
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

            {status === 'loading' && (
              <Card className="p-14 text-center text-[14px] text-ink-muted">Loading openings…</Card>
            )}

            {status === 'error' && (
              <Card>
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
              </Card>
            )}

            {status === 'ready' && jobs.length === 0 && (
              <Card>
                <EmptyState
                  icon={Search}
                  title="No openings match"
                  subtitle="Try a different search, or clear it to see all of them."
                />
              </Card>
            )}

            <ul className="flex flex-col gap-3">
              {jobs.map((job) => (
                <li key={job.id}>
                  <JobCard job={job} stats={stats[job.id]} layout="row" />
                </li>
              ))}
            </ul>

            {hasMore && (
              <div className="mt-5 flex justify-center">
                <Button variant="ghost" onClick={loadMore} disabled={isLoadingMore}>
                  {isLoadingMore ? 'Loading…' : 'Load more'}
                </Button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
