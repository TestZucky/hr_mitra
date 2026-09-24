import { TriangleAlert, Users } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/EmptyState';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Select } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { fetchJobs } from '@/features/jobs/api';
import { CandidatesTable } from '@/features/jobs/components/CandidatesTable';
import {
  APPLICATION_SORTS,
  APPLICATION_STATUS_FILTERS,
  NARROWING_BY_FILTER,
  SCREENING_STATUS_FILTERS,
  type ScreeningFilter,
} from '@/features/jobs/constants';
import type { ApplicationSort, ApplicationStatus, JobBrief } from '@/types';
import { NO_OPENING } from './api';
import { useCandidates } from './useCandidates';

/**
 * Every candidate, across every opening (T37).
 *
 * Candidates used to be found only inside the opening they were sent to, and
 * the ones that matched no opening had a link and a page of their own on
 * `/jobs`. This is the one place to track everybody: each row says which
 * opening it is in, and "Didn't match any opening" is one value of the opening
 * filter rather than somewhere else to look.
 *
 * **The filters live in the address**, as on an opening's page: a filtered
 * list is a link somebody can keep, a reload keeps it, and the candidate page
 * links back to exactly this list narrowed to the ones that matched nothing.
 */
export function CandidatesPage() {
  const [params, setParams] = useSearchParams();
  const decision = (SCREENING_STATUS_FILTERS.find((option) => option === params.get('decision')) ??
    'All') as ScreeningFilter;
  const stage = params.get('status') ?? '';
  const sort: ApplicationSort = params.get('sort') === 'oldest' ? 'oldest' : 'newest';
  const opening = params.get('opening') ?? '';

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    // Replace, not push: filtering is not a place in history.
    setParams(next, { replace: true });
  };

  const openings = useOpeningOptions();
  const { candidates, status, error, hasMore, isLoadingMore, loadMore, retry } = useCandidates({
    opening: opening || undefined,
    decision: NARROWING_BY_FILTER[decision],
    status: (stage in APPLICATION_STATUS_FILTERS && stage ? stage : undefined) as
      ApplicationStatus | undefined,
    sort,
  });
  const isFiltered = decision !== 'All' || stage !== '' || opening !== '';

  return (
    <div className="p-4 sm:p-6 lg:p-10">
      <PageHeader title="Candidates" subtitle="Everyone you have added, across every opening" />

      {/* The decision on the left and the three dropdowns on the right, from
          `sm` up — the same bar an opening's list has, with the opening added. */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <FilterTabs
          label="Filter candidates by screening decision"
          options={SCREENING_STATUS_FILTERS}
          value={decision}
          onChange={(value) => set('decision', value === 'All' ? '' : value)}
          size="sm"
        />
        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label="Filter candidates by opening"
            className="sm:w-auto"
            value={opening}
            onChange={(event) => set('opening', event.target.value)}
          >
            <option value="">All openings</option>
            {openings.map((job) => (
              <option key={job.id} value={job.id}>
                {job.title}
              </option>
            ))}
            <option value={NO_OPENING}>Didn&apos;t match any opening</option>
          </Select>
          <label className="flex items-center gap-2 text-[12px] font-medium text-ink-muted">
            Stage
            <Select
              aria-label="Filter candidates by stage"
              className="sm:w-auto"
              value={stage in APPLICATION_STATUS_FILTERS ? stage : ''}
              onChange={(event) => set('status', event.target.value)}
            >
              {Object.entries(APPLICATION_STATUS_FILTERS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </label>
          <Select
            aria-label="Sort candidates"
            className="sm:w-auto"
            value={sort}
            onChange={(event) => set('sort', event.target.value)}
          >
            {Object.entries(APPLICATION_SORTS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </div>
      </div>

      {status === 'loading' && (
        <div className="p-14 text-center text-[14px] text-ink-muted">Loading candidates…</div>
      )}

      {status === 'error' && candidates.length === 0 && (
        <EmptyState
          icon={TriangleAlert}
          title="Could not load your candidates"
          subtitle={error?.message ?? ''}
          action={
            <Button variant="ghost" onClick={retry}>
              Try again
            </Button>
          }
        />
      )}

      {/* Nothing at all is a different thing from nothing matching: only the
          first is solved by sending CVs, and that happens on the jobs page. */}
      {status === 'ready' && candidates.length === 0 && !isFiltered && (
        <EmptyState
          icon={Users}
          title="No candidates yet"
          subtitle="CVs you add on the jobs page, or on an opening, show up here."
        />
      )}

      {status !== 'loading' && (candidates.length > 0 || isFiltered) && !error && (
        <CandidatesTable applications={candidates} isFiltered={isFiltered} withOpening />
      )}

      {hasMore && (
        <div className="mt-5 flex justify-center">
          <Button variant="ghost" onClick={loadMore} disabled={isLoadingMore}>
            {isLoadingMore ? 'Loading…' : 'Load more candidates'}
          </Button>
        </div>
      )}
    </div>
  );
}

/**
 * The openings the filter offers, newest first. Asked once; a failure leaves
 * only "All openings" and "Didn't match", which still work.
 *
 * Archived openings are not offered — the list is the ones in play — but their
 * candidates are still in "All openings", which is what the page is for.
 */
function useOpeningOptions(): JobBrief[] {
  const [openings, setOpenings] = useState<JobBrief[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    fetchJobs({ limit: 100 }, controller.signal)
      .then((page) => setOpenings(page.items.map(({ id, title }) => ({ id, title }))))
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  return openings;
}
