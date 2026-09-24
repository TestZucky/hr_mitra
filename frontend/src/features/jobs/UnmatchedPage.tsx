import { FileQuestion, TriangleAlert } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/EmptyState';
import { PageHeader } from '@/components/ui/PageHeader';
import { paths } from '@/routes/paths';
import { CandidatesTable } from './components/CandidatesTable';
import { useUnmatched } from './useUnmatched';

/**
 * CVs sent from the jobs list that matched none of the HR's openings (T35.1).
 *
 * Kept rather than dropped: they were paid for, and the opening they fit may
 * be the one created next week. Each row opens the candidate as any other
 * does, where the screening says why it matched nothing. Until the
 * all-candidates page exists this is the only place they can be found.
 */
export function UnmatchedPage() {
  const { applications, status, error, hasMore, isLoadingMore, loadMore, retry } = useUnmatched();

  return (
    <div className="p-4 sm:p-6 lg:p-10">
      <PageHeader
        title="Didn't match any opening"
        subtitle="CVs you sent from the jobs list that fit none of your openings."
        backTo={paths.jobs}
      />

      {status === 'loading' && (
        <div className="p-14 text-center text-[14px] text-ink-muted">Loading CVs…</div>
      )}

      {status === 'error' && applications.length === 0 && (
        <EmptyState
          icon={TriangleAlert}
          title="Could not load these CVs"
          subtitle={error?.message ?? ''}
          action={
            <Button variant="ghost" onClick={retry}>
              Try again
            </Button>
          }
        />
      )}

      {status !== 'loading' && !error && applications.length === 0 && (
        <EmptyState
          icon={FileQuestion}
          title="Every CV found an opening"
          subtitle="CVs you send from the jobs list that fit none of your openings land here."
        />
      )}

      {applications.length > 0 && <CandidatesTable applications={applications} />}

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
