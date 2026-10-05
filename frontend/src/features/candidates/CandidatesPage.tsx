import { Search, TriangleAlert, Users, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/EmptyState';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Input, Select } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { Pager } from '@/components/ui/Pager';
import { fetchJobs } from '@/features/jobs/api';
import { CandidatesTable } from '@/features/jobs/components/CandidatesTable';
import { SkippedFilesNote } from '@/features/jobs/components/SkippedFilesNote';
import {
  APPLICATION_STATUS_FILTERS,
  NARROWING_BY_FILTER,
  SCREENING_STATUS_FILTERS,
  type ScreeningFilter,
} from '@/features/jobs/constants';
import type { ApplicationStatus, InterviewNarrowing, JobBrief } from '@/types';
import { ATTENTION_PILES, NO_OPENING } from './api';
import { CANDIDATES_PAGE_SIZE, useCandidates } from './useCandidates';
import { useSkippedCandidates } from './useSkippedCandidates';

/** The interview filters the overview links to, as their chips say them. */
const INTERVIEW_FILTERS: Record<InterviewNarrowing, string> = {
  UNSURE: 'Interview needs your decision',
  EXPIRED: 'Interview link expired',
  NO_LINK: 'No AI interview link',
};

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
 *
 * **Three filters and nothing else**: a search box (email, or name), the
 * opening, and the screening decision. Stage and sort were an opening's list's
 * controls copied over, and here they were noise, newest first is the order.
 */
export function CandidatesPage() {
  const [params, setParams] = useSearchParams();
  const decision = (SCREENING_STATUS_FILTERS.find((option) => option === params.get('decision')) ??
    'All') as ScreeningFilter;
  const search = params.get('search') ?? '';
  const opening = params.get('opening') ?? '';
  // Only ever arrives in a link, from one of the overview's cards,
  // so it has a chip to clear rather than a control of its own.
  const stage = params.get('status') ?? '';
  const stageLabel =
    stage !== '' && stage in APPLICATION_STATUS_FILTERS
      ? APPLICATION_STATUS_FILTERS[stage as keyof typeof APPLICATION_STATUS_FILTERS]
      : null;
  // The same: only the overview's interview cards link here with one.
  const interview = params.get('interview') ?? '';
  const interviewLabel =
    interview in INTERVIEW_FILTERS ? INTERVIEW_FILTERS[interview as InterviewNarrowing] : null;
  // And this: the overview counts only openings still in use.
  const active = params.get('active') === 'true';
  // And this: a card's list leaves out the ones marked done in its pile.
  const undone = params.get('undone') ?? '';
  const undonePile = ATTENTION_PILES.find((pile) => pile === undone);

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    // Replace, not push: filtering is not a place in history.
    setParams(next, { replace: true });
  };

  const openings = useOpeningOptions();
  const { candidates, status, error, retry, ...paging } = useCandidates({
    opening: opening || undefined,
    decision: NARROWING_BY_FILTER[decision],
    status: stageLabel ? (stage as ApplicationStatus) : undefined,
    interview: interviewLabel ? (interview as InterviewNarrowing) : undefined,
    active: active || undefined,
    undone: undonePile,
    search: search.trim() || undefined,
  });
  // The rows' ids and statuses, so the note is asked again when they move.
  const revision = candidates.map((each) => `${each.id}:${each.status}`).join('|');
  const skipped = useSkippedCandidates(opening || undefined, revision);
  const isFiltered =
    decision !== 'All' ||
    search.trim() !== '' ||
    opening !== '' ||
    stageLabel !== null ||
    interviewLabel !== null ||
    active ||
    undonePile !== undefined;

  return (
    <div className="p-4 sm:p-6 lg:p-10">
      <PageHeader title="Candidates" subtitle="Everyone you have added, across every opening" />

      {/* The search and the opening on the left, the decision on the right,
          from `sm` up; stacked below it. */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 max-sm:w-full">
          <div className="relative max-sm:w-full sm:w-[260px]">
            <Search
              size={15}
              strokeWidth={1.75}
              aria-hidden
              className="absolute top-1/2 left-3 -translate-y-1/2 text-ink-subtle"
            />
            <Input
              type="search"
              aria-label="Search candidates by email or name"
              value={search}
              onChange={(event) => set('search', event.target.value)}
              placeholder="Search by email or name…"
              className="pl-9"
            />
          </div>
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
          {stageLabel && (
            <FilterChip label={stageLabel} clear="Clear stage" onClear={() => set('status', '')} />
          )}
          {interviewLabel && (
            <FilterChip
              label={interviewLabel}
              clear="Clear interview filter"
              onClear={() => set('interview', '')}
            />
          )}
          {active && (
            <FilterChip
              label="Active openings"
              clear="Show closed and archived openings too"
              onClear={() => set('active', '')}
            />
          )}
          {undonePile && (
            <FilterChip
              label="Not marked done"
              clear="Show the ones marked done too"
              onClear={() => set('undone', '')}
            />
          )}
        </div>
        <FilterTabs
          label="Filter candidates by screening decision"
          options={SCREENING_STATUS_FILTERS}
          value={decision}
          onChange={(value) => set('decision', value === 'All' ? '' : value)}
          size="sm"
        />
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

      {status === 'ready' && (
        <div className="mb-3">
          <SkippedFilesNote skipped={skipped} />
        </div>
      )}

      {status !== 'loading' && (candidates.length > 0 || isFiltered) && !error && (
        <CandidatesTable applications={candidates} isFiltered={isFiltered} withOpening />
      )}

      {status === 'ready' && (
        <Pager
          label="Candidate pages"
          index={paging.page}
          pageSize={CANDIDATES_PAGE_SIZE}
          shown={candidates.length}
          hasPrevious={paging.hasPrevious}
          hasNext={paging.hasNext}
          onPrevious={paging.previous}
          onNext={paging.next}
        />
      )}
    </div>
  );
}

/**
 * The openings the filter offers, newest first. Asked once; a failure leaves
 * only "All openings" and "Didn't match", which still work.
 *
 * Archived openings are not offered, the list is the ones in play, but their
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

/** A filter that only arrives in a link, with the one control it needs. */
function FilterChip({
  label,
  clear,
  onClear,
}: {
  label: string;
  clear: string;
  onClear: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClear}
      className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-primary-line bg-primary-tint px-3 py-1 text-[12px] font-medium text-primary hover:bg-primary-soft touch:min-h-11"
    >
      {label}
      <X size={12} strokeWidth={2.25} aria-label={clear} />
    </button>
  );
}
