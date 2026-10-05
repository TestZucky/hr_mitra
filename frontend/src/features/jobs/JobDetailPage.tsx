import {
  Archive,
  Ban,
  Banknote,
  Building2,
  Calendar,
  CircleX,
  Clock,
  Copy,
  Loader,
  Link2Off,
  Lock,
  MapPin,
  Pause,
  PhoneOff,
  Play,
  RotateCcw,
  SearchX,
  Send,
  TriangleAlert,
  Users,
  type LucideIcon,
} from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link, Navigate, useLocation, useNavigate, useParams, useSearchParams } from 'react-router';
import { BackButton } from '@/components/ui/BackButton';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { ConfirmDialog, type ConfirmPoint } from '@/components/ui/ConfirmDialog';
import { Dialog } from '@/components/ui/Dialog';
import { EmptyState } from '@/components/ui/EmptyState';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Select } from '@/components/ui/FormControls';
import { Pager } from '@/components/ui/Pager';
import { Tabs } from '@/components/ui/Tabs';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatSalaryRange } from '@/lib/format';
import { paths } from '@/routes/paths';
import type { ApplicationStats, ApplicationStatus, ApplicationSummary, JobStatus } from '@/types';
import { archiveJob, changeJobStatus, restoreJob } from './api';
import { CandidatesTable } from './components/CandidatesTable';
import { CvUploadCard } from './components/CvUploadCard';
import { AiCallsFilter } from './components/AiCallsFilter';
import { MatchBarFilter } from './components/MatchBarFilter';
import { PipelineCard } from './components/PipelineCard';
import { RequirementsCard } from './components/RequirementsCard';
import {
  APPLICATION_SORTS,
  APPLICATION_STATUS_FILTERS,
  NARROWING_BY_FILTER,
  SCREENING_STATUS_FILTERS,
  type ScreeningFilter,
} from './constants';
import { whereText } from './locations';
import { useApplicationStats } from './useApplicationStats';
import { useSkippedFiles } from './useSkippedFiles';
import { useRequirements } from './useRequirements';
import { APPLICATIONS_PAGE_SIZE, useApplications, type ApplicationsState } from './useApplications';
import { useJob } from './useJob';

function MetaItem({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <span className="flex items-center gap-1">
      <Icon size={13} strokeWidth={1.75} /> {children}
    </span>
  );
}

/** The page's own chrome, so every state keeps the way back to the list. */
function DetailShell({ children }: { children: ReactNode }) {
  return (
    <div className="p-4 sm:p-6 lg:p-10">
      <div className="mb-6 flex items-start gap-3">
        <BackButton to={paths.jobs} label="Back to jobs" className="mt-0.5" />
      </div>
      {children}
    </div>
  );
}

/**
 * The filters live in the URL, so a refresh keeps them (T20.2), and so a
 * filtered list is a link somebody can send to themselves. Anything unknown in
 * the address is ignored rather than trusted: the server validates what it is
 * given, and a hand-edited parameter should leave the page working.
 */
function useFilterParams() {
  const [params, setParams] = useSearchParams();

  const decision = SCREENING_STATUS_FILTERS.find((option) => option === params.get('decision'));
  const status = params.get('status') ?? '';
  const sort = params.get('sort') === 'oldest' ? 'oldest' : 'newest';
  // Which section is showing, so a reload or a shared link keeps it.
  const tab: 'candidates' | 'details' = params.get('tab') === 'details' ? 'details' : 'candidates';

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    // Replace, not push: filtering is not a place in history, and a back button
    // that walks a person keystroke by keystroke out of a search is worse than
    // one that leaves the page.
    setParams(next, { replace: true });
  };

  return {
    decision: decision ?? ('All' as ScreeningFilter),
    status: status in APPLICATION_STATUS_FILTERS ? status : '',
    sort: sort as keyof typeof APPLICATION_SORTS,
    tab,
    set,
  };
}

export function JobDetailPage() {
  const { jobId = '' } = useParams();
  const filters = useFilterParams();
  const { job, status, error, isMissing, retry, apply } = useJob(jobId);
  const applications = useApplications(jobId, {
    decision: NARROWING_BY_FILTER[filters.decision],
    status: (filters.status || undefined) as ApplicationStatus | undefined,
    sort: filters.sort,
  });
  // Asked again when the rows change and when the bar moves: moving it
  // re-labels candidates (D23) without changing a single row.
  const stats = useApplicationStats(jobId, `${applications.revision}:${job?.minMatchPercent}`);
  const skipped = useSkippedFiles(jobId, applications.revision);

  // Opened by the create flow's navigation, once: a reload or a link to this
  // page is somebody coming back to it, not somebody who has just made it.
  const location = useLocation();
  const [reviewing, setReviewing] = useState(
    (location.state as { review?: boolean } | null)?.review === true,
  );

  const isFiltered = filters.decision !== 'All' || filters.status !== '';
  const archived = job?.archivedAt != null;

  if (status === 'loading') {
    return (
      <DetailShell>
        <div className="py-12 text-center text-[14px] text-ink-muted">Loading opening…</div>
      </DetailShell>
    );
  }

  // 404 means the job is not the caller's, or never existed, the API answers
  // the same either way, deliberately. Said out loud rather than redirected to
  // the list, which leaves somebody who followed a stale link wondering whether
  // they clicked the wrong thing.
  if (isMissing) {
    return (
      <DetailShell>
        <EmptyState
          icon={SearchX}
          title="That opening is not here"
          subtitle="It may have been deleted, or the link may belong to another account."
        />
        <div className="flex justify-center">
          <Link to={paths.jobs} className={buttonStyles({ variant: 'ghost' })}>
            Back to jobs
          </Link>
        </div>
      </DetailShell>
    );
  }

  if (status === 'error' || job === null) {
    return (
      <DetailShell>
        <EmptyState
          icon={TriangleAlert}
          title="Could not load this opening"
          subtitle={error?.message ?? 'Something went wrong.'}
        />
        <div className="flex justify-center">
          <Button variant="ghost" onClick={retry}>
            Try again
          </Button>
        </div>
        {error?.traceId && (
          <div className="mt-3 text-center text-[11px] text-ink-faint">
            Reference: <span className="font-mono">{error.traceId}</span>
          </div>
        )}
      </DetailShell>
    );
  }

  // A draft made from a JD alone has its form still to check (JD-first,
  // 2026-10-05): that is the page for it, not this one.
  if (job.status === 'DRAFT' && job.reviewedAt === null && !archived) {
    return <Navigate to={paths.jobSetup(job.id)} replace />;
  }

  return (
    <div className="p-4 sm:p-6 lg:p-10">
      {/* On a phone the actions take a row of their own under the title,
          lined up with it rather than with the back button, beside it they
          squeezed a job title into a column one word wide. */}
      <header className="mb-6 flex flex-wrap items-start gap-3">
        <BackButton to={paths.jobs} label="Back to jobs" className="mt-0.5" />
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <h1 className="text-[22px] font-semibold tracking-[-0.5px] text-ink">{job.title}</h1>
            <Badge status={archived ? 'ARCHIVED' : job.status} />
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-ink-muted">
            {/* All three were added to `jobs` after rows existed, so an older
                opening genuinely has none, better a shorter line than "null". */}
            {job.department && <MetaItem icon={Building2}>{job.department}</MetaItem>}
            {whereText(job.location, job.workMode) && (
              <MetaItem icon={MapPin}>{whereText(job.location, job.workMode)}</MetaItem>
            )}
            <MetaItem icon={Banknote}>
              {formatSalaryRange(job.salaryMin, job.salaryMax, job.salaryPeriod)}
            </MetaItem>
            {job.experience && <MetaItem icon={Clock}>{job.experience}</MetaItem>}
            {job.noticePeriod && <MetaItem icon={Calendar}>{job.noticePeriod} notice</MetaItem>}
          </div>
        </div>
        <div className="flex shrink-0 flex-wrap items-start justify-end gap-2 max-sm:w-full max-sm:justify-start max-sm:pl-12">
          {!archived && (
            <StatusActions
              jobId={job.id}
              status={job.status}
              unusedLinks={stats?.waiting ?? null}
              onChanged={retry}
            />
          )}
          {/* A new opening filled in from this one (2026-10-02), from any
              state: the usual way to hire for a similar role, or for this
              one again once it is closed. */}
          <Link
            to={`${paths.createJob}?from=${encodeURIComponent(job.id)}`}
            className={buttonStyles({ variant: 'ghost' })}
          >
            <Copy size={14} strokeWidth={1.75} aria-hidden /> Duplicate
          </Link>
          {!archived && (
            <ArchiveButton
              jobId={job.id}
              candidateCount={stats?.total ?? null}
              unusedLinks={stats?.waiting ?? null}
            />
          )}
        </div>
      </header>

      {archived && <ArchivedBanner jobId={job.id} onRestored={retry} />}

      {/* Straight after creating it (T36): the summary as it is read out of the
          description, to check and correct before anything is screened
          against it, and the button that makes it take CVs. Mounted only while
          it is open: closed, it still asked for the requirements twice more
          (its own copy and its card's) on every opening's page. */}
      {reviewing && job.status === 'DRAFT' && !archived && (
        <ReviewDialog
          jobId={job.id}
          title={job.title}
          open
          onClose={() => setReviewing(false)}
          onPublished={() => {
            setReviewing(false);
            retry();
          }}
        />
      )}

      {job.status === 'DRAFT' && !archived ? (
        <DraftBody jobId={job.id} />
      ) : (
        <>
          {/* **The counts and the upload side by side.** The counts are what
              a filter below is chosen from, and sending CVs is the thing an HR
              does most on this page, both belong above the tabs, where they
              are the same whichever tab is open. On a phone they stack. */}
          <div className="mb-6 grid gap-5 max-lg:items-start lg:grid-cols-3">
            <PipelineCard stats={stats} className="min-w-0 lg:col-span-2" />
            {/* The upload tells the list when CVs have landed, rather than the
                list finding out on its next poll, the rows should appear as
                the card says they were added, not four seconds later. */}
            <CvUploadCard
              jobId={job.id}
              jobStatus={job.status}
              archived={archived}
              onUploaded={applications.refresh}
              className="mb-0 min-w-0"
            />
          </div>

          <Tabs
            label="Opening sections"
            className="mb-5"
            value={filters.tab}
            onChange={(tab) => filters.set('tab', tab === 'candidates' ? '' : tab)}
            tabs={[
              {
                value: 'candidates',
                label: (
                  <>
                    Candidates
                    {stats !== null && (
                      <span className="ml-1.5 rounded-full bg-surface-hover px-1.5 py-px text-[11px] text-ink-muted tabular-nums">
                        {stats.total}
                      </span>
                    )}
                  </>
                ),
              },
              { value: 'details', label: 'Job details' },
            ]}
          />

          {filters.tab === 'details' ? (
            <RequirementsCard
              jobId={job.id}
              jobStatus={job.status}
              archived={archived}
              className="mb-0 max-w-[920px]"
            />
          ) : (
            <>
              {/* Every control writes to the address bar and nothing else: the list is
            the server's answer to what is in it, so there is no second copy of
            the filter state to keep in step. */}
              <div className="mb-3 flex flex-col gap-3">
                {/* The decision on the left and the two dropdowns on the right, from
      `sm` up; stacked below it. **No search box**: it matched names, files and
      skills, and on one opening's list the tabs and the stage already narrow it
      as far as anybody went. The API still takes `search` for the day something
      asks for it. */}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <FilterTabs
                      label="Filter candidates by screening decision"
                      options={SCREENING_STATUS_FILTERS}
                      value={filters.decision}
                      onChange={(value) => filters.set('decision', value === 'All' ? '' : value)}
                      size="sm"
                    />
                    <MatchBarFilter
                      job={job}
                      onChanged={(saved) => {
                        apply(saved);
                        applications.refresh();
                      }}
                      editable={!archived && job.status !== 'CLOSED'}
                    />
                    <AiCallsFilter
                      job={job}
                      used={stats?.aiCallsUsed ?? null}
                      onChanged={(saved) => {
                        apply(saved);
                        applications.refresh();
                      }}
                      editable={!archived && job.status !== 'CLOSED'}
                    />
                  </div>
                  {/* On a phone the two dropdowns share one row, half each. */}
                  <div className="flex flex-wrap items-center gap-2 max-sm:grid max-sm:w-full max-sm:grid-cols-2">
                    {/* Labelled on screen, not only for a screen reader: "Any status" beside
          tabs that are also a kind of status did not say which one it was. This
          is how far the CV has got, or what the HR decided, not what the
          screening concluded. */}
                    <label className="flex min-w-0 items-center gap-2 text-[12px] font-medium text-ink-muted">
                      {/* Said by the dropdown's own first option on a phone. */}
                      <span className="max-sm:sr-only">Stage</span>
                      <Select
                        containerClassName="min-w-0 max-sm:flex-1"
                        aria-label="Filter candidates by stage"
                        className="sm:w-auto"
                        value={filters.status}
                        onChange={(event) => filters.set('status', event.target.value)}
                      >
                        {Object.entries(APPLICATION_STATUS_FILTERS).map(([value, label]) => (
                          <option key={value} value={value}>
                            {label}
                          </option>
                        ))}
                      </Select>
                    </label>
                    <Select
                      containerClassName="min-w-0"
                      aria-label="Sort candidates"
                      className="sm:w-auto"
                      value={filters.sort}
                      onChange={(event) => filters.set('sort', event.target.value)}
                    >
                      {Object.entries(APPLICATION_SORTS).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>
                <ListNote applications={applications} stats={stats} />
                <SkippedNote skipped={skipped} />
              </div>

              <CandidatesTable applications={applications.applications} isFiltered={isFiltered} />

              {/* The opening's total only while nothing narrows the list: under
                  a filter it would be the size of a different list. */}
              <Pager
                label="Candidate pages"
                index={applications.page}
                pageSize={APPLICATIONS_PAGE_SIZE}
                shown={applications.applications.length}
                total={isFiltered ? null : stats?.total}
                hasPrevious={applications.hasPrevious}
                hasNext={applications.hasNext}
                onPrevious={applications.previous}
                onNext={applications.next}
              />
            </>
          )}
        </>
      )}
    </div>
  );
}

/**
 * Archiving, with the sentence that makes it a decision rather than a click.
 *
 * **This is the product's "delete this job"**, and the only reason it can be
 * offered is that it destroys nothing, so the confirmation says exactly that,
 * with the number of candidates it is keeping. A dialog that said "this cannot
 * be undone" would be frightening *and* untrue.
 */
function ArchiveButton({
  jobId,
  candidateCount,
  unusedLinks,
}: {
  jobId: string;
  candidateCount: number | null;
  unusedLinks: number | null;
}) {
  const navigate = useNavigate();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  const archive = async () => {
    setBusy(true);
    setFailed(null);
    try {
      await archiveJob(jobId);
      // Back to the list, which is where the opening has just left from,
      // staying on a page for a job that is no longer in the list is the
      // confusing half of a successful action.
      navigate(paths.jobs);
    } catch (cause: unknown) {
      setFailed(
        cause instanceof ApiError ? cause.message : 'Could not archive this opening. Try again.',
      );
      setBusy(false);
      setAsking(false);
    }
  };

  return (
    <div className="shrink-0">
      <Button variant="ghost" onClick={() => setAsking(true)}>
        <Archive size={14} strokeWidth={1.75} aria-hidden /> Archive
      </Button>
      {failed && (
        <p role="alert" className="mt-2 text-[12px] text-reject sm:text-right">
          {failed}
        </p>
      )}
      <ConfirmDialog
        open={asking}
        title="Archive this opening?"
        confirmLabel={busy ? 'Archiving…' : 'Archive it'}
        busy={busy}
        onConfirm={() => void archive()}
        onCancel={() => setAsking(false)}
        lead="It leaves your jobs list. You can restore it anytime."
        points={[
          { icon: Ban, text: 'Takes no more CVs or changes.' },
          { icon: Users, text: keptSentence(candidateCount) },
          ...linksPoint(unusedLinks, 'pauses until you restore it', 'pause until you restore it'),
          { icon: RotateCcw, text: 'Restore from Profile → Archived openings.' },
        ]}
      />
    </div>
  );
}

/**
 * The moves an opening can make from where it is (T36): publish a draft, pause
 * or resume recruiting, close.
 *
 * **Pause and Close ask first**, because both reach candidates who already
 * hold an interview link: a pause holds those links, a close cancels them.
 * Closing also stops CVs, freezes the requirements its candidates were judged
 * against, and cannot be undone, so it says so before it happens and points at
 * Archive for somebody who only wanted it off their list. Publishing and
 * resuming are one click, each is the thing the HR came to do.
 */
type Move = 'OPEN' | 'HOLD' | 'CLOSED';

/** Said before publishing, wherever it is done from (2026-10-02): once
 * published, the summary is fixed, so this is the moment to check it. */
const PUBLISH_TITLE = 'Ready to publish?';
const PUBLISH_LEAD = 'Check the description and requirements once more. After publishing:';
const PUBLISH_POINTS: ConfirmPoint[] = [
  { icon: Lock, text: 'The job description and requirements lock.' },
  { icon: Users, text: 'Every candidate is scored against them.' },
  { icon: RotateCcw, text: 'To change them later, close this and create a new opening.' },
];

const ONE_CLICK: Record<Exclude<JobStatus, 'CLOSED'>, { to: Move; label: string; busy: string }> = {
  DRAFT: { to: 'OPEN', label: 'Publish', busy: 'Publishing…' },
  OPEN: { to: 'HOLD', label: 'Pause', busy: 'Pausing…' },
  HOLD: { to: 'OPEN', label: 'Resume', busy: 'Resuming…' },
};

const ONE_CLICK_ICON = { DRAFT: Send, OPEN: Pause, HOLD: Play } as const;

function StatusActions({
  jobId,
  status,
  unusedLinks,
  onChanged,
}: {
  jobId: string;
  status: JobStatus;
  unusedLinks: number | null;
  onChanged: () => void;
}) {
  const [busy, setBusy] = useState<Move | null>(null);
  const [asking, setAsking] = useState<'PUBLISH' | 'HOLD' | 'CLOSED' | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  if (status === 'CLOSED') return null;

  const move = async (to: Move) => {
    setBusy(to);
    setFailed(null);
    try {
      await changeJobStatus(jobId, to);
      setAsking(null);
      // Refetch, as a restore does: the badge, the upload card and the
      // requirements' Edit button all read the status from the job.
      onChanged();
    } catch (cause: unknown) {
      setFailed(cause instanceof ApiError ? cause.message : 'Could not change this opening.');
      setAsking(null);
    } finally {
      setBusy(null);
    }
  };

  const next = ONE_CLICK[status];
  const Icon = ONE_CLICK_ICON[status];

  // Not `text-right` on the wrapper: the dialog renders inside it and would
  // inherit it, which right-aligns a paragraph of prose.
  return (
    <div>
      <div className="flex gap-2">
        <Button
          // Publishing is the step a draft exists for, so it is the primary
          // button; pausing and resuming are not the page's main action.
          variant={status === 'DRAFT' ? 'primary' : 'ghost'}
          disabled={busy !== null}
          onClick={() =>
            status === 'DRAFT'
              ? setAsking('PUBLISH')
              : next.to === 'HOLD'
                ? setAsking('HOLD')
                : void move(next.to)
          }
        >
          <Icon size={14} strokeWidth={1.75} aria-hidden />
          {busy === next.to ? next.busy : next.label}
        </Button>
        <Button variant="ghost" disabled={busy !== null} onClick={() => setAsking('CLOSED')}>
          <CircleX size={14} strokeWidth={1.75} aria-hidden /> Close
        </Button>
      </div>
      {failed && (
        <p role="alert" className="mt-2 text-[12px] text-reject sm:text-right">
          {failed}
        </p>
      )}
      <ConfirmDialog
        open={asking === 'PUBLISH'}
        title={PUBLISH_TITLE}
        confirmLabel={busy === 'OPEN' ? 'Publishing…' : 'Publish'}
        confirmVariant="primary"
        busy={busy === 'OPEN'}
        onConfirm={() => void move('OPEN')}
        onCancel={() => setAsking(null)}
        lead={PUBLISH_LEAD}
        points={PUBLISH_POINTS}
      />
      <ConfirmDialog
        open={asking === 'HOLD'}
        title="Pause this opening?"
        confirmLabel={busy === 'HOLD' ? 'Pausing…' : 'Pause it'}
        confirmVariant="primary"
        busy={busy === 'HOLD'}
        onConfirm={() => void move('HOLD')}
        onCancel={() => setAsking(null)}
        lead="You can resume it anytime."
        points={[
          { icon: Ban, text: 'Takes no CVs.' },
          { icon: PhoneOff, text: 'Sends no new interview links.' },
          ...linksPoint(unusedLinks, 'pauses until you resume it', 'pause until you resume it'),
        ]}
      />
      <ConfirmDialog
        open={asking === 'CLOSED'}
        title="Close this opening?"
        confirmLabel={busy === 'CLOSED' ? 'Closing…' : 'Close it'}
        busy={busy === 'CLOSED'}
        onConfirm={() => void move('CLOSED')}
        onCancel={() => setAsking(null)}
        lead="This cannot be undone."
        points={[
          { icon: Ban, text: 'Takes no more CVs, and the requirements lock.' },
          { icon: Users, text: 'Its candidates stay.' },
          ...linksPoint(
            unusedLinks,
            'stops working; the candidate is not emailed',
            'stop working; candidates are not emailed',
          ),
          { icon: Pause, text: 'Only need a break? Pause instead. Tidying up? Archive.' },
        ]}
      />
    </div>
  );
}

/** The point about interview links nobody has used yet and what happens to
 * them (`one` for a single link, `many` otherwise), or nothing when the stats
 * say there are none. */
function linksPoint(unusedLinks: number | null, one: string, many: string): ConfirmPoint[] {
  if (unusedLinks === 0) return [];
  const text =
    unusedLinks === null
      ? `Any unused interview links ${many}.`
      : unusedLinks === 1
        ? `1 unused interview link ${one}.`
        : `${unusedLinks} unused interview links ${many}.`;
  return [{ icon: Link2Off, text }];
}

/**
 * A draft's page: the summary to review, and why there is nothing to upload
 * to yet (T36). No stats, no candidate list, a draft has neither, and a list
 * saying "no candidates yet" invites a CV the opening would refuse.
 */
function DraftBody({ jobId }: { jobId: string }) {
  return (
    <div className="grid items-start gap-5 lg:grid-cols-3">
      <RequirementsCard jobId={jobId} jobStatus="DRAFT" className="mb-0 min-w-0 lg:col-span-2" />
      <div className="rounded-md border border-dashed border-line-strong bg-surface-muted px-5 py-6 text-center">
        <div className="text-[14px] font-semibold text-ink">Not taking CVs yet</div>
        <p className="mx-auto mt-1.5 max-w-[34ch] text-[13px] leading-[1.6] text-ink-muted">
          Check the job summary, then publish this opening to start adding candidate CVs.
        </p>
      </div>
    </div>
  );
}

/**
 * Review, then publish, the step between creating an opening and sending CVs
 * to it (T36).
 *
 * The summary is the requirements card itself, editable here as on the page.
 * **Publish waits while the description is still being read**: CVs sent to an
 * opening whose requirements nobody has read are screened against nothing,
 * and come back as REVIEW for no reason the HR can see.
 */
function ReviewDialog({
  jobId,
  title,
  open,
  onClose,
  onPublished,
}: {
  jobId: string;
  title: string;
  open: boolean;
  onClose: () => void;
  onPublished: () => void;
}) {
  // Only for "is it still being read", the card below keeps its own copy for
  // editing. Both poll while it is PENDING.
  const { answer } = useRequirements(jobId);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const stillReading = answer === null || answer.status === 'PENDING';

  const publish = async () => {
    setBusy(true);
    setFailed(null);
    try {
      await changeJobStatus(jobId, 'OPEN');
      onPublished();
    } catch (cause: unknown) {
      setFailed(cause instanceof ApiError ? cause.message : 'Could not publish this opening.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      aria-labelledby="review-title"
      // `open:flex`, not `flex`: a plain display class beats the browser's
      // own `dialog:not([open]) { display: none }`, and a closed dialog stays
      // on the page.
      className="inset-0 m-auto max-h-[min(88vh,860px)] w-[min(92vw,880px)] flex-col rounded-lg border border-line p-0 shadow-lg open:flex"
    >
      <div className="border-b border-line px-6 py-4">
        <h2 id="review-title" className="text-[17px] font-semibold text-ink">
          Review and publish
        </h2>
        <p className="mt-0.5 text-[13px] text-ink-muted">
          {title}: check the summary, fix anything that is wrong, then publish to start taking CVs.
        </p>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-6">
        <RequirementsCard jobId={jobId} jobStatus="DRAFT" className="mb-0" />
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-6 py-4">
        {failed && (
          <p role="alert" className="mr-auto text-[12px] text-reject">
            {failed}
          </p>
        )}
        <Button variant="ghost" onClick={onClose} disabled={busy}>
          Later
        </Button>
        <Button onClick={() => setConfirming(true)} disabled={busy || stillReading}>
          <Send size={14} strokeWidth={1.75} aria-hidden />
          {busy ? 'Publishing…' : stillReading ? 'Reading the description…' : 'Publish'}
        </Button>
      </div>
      <ConfirmDialog
        open={confirming}
        title={PUBLISH_TITLE}
        confirmLabel={busy ? 'Publishing…' : 'Publish'}
        confirmVariant="primary"
        busy={busy}
        onConfirm={() => {
          setConfirming(false);
          void publish();
        }}
        onCancel={() => setConfirming(false)}
        lead={PUBLISH_LEAD}
        points={PUBLISH_POINTS}
      />
    </Dialog>
  );
}

/**
 * What archiving keeps, counted.
 *
 * Three sentences and not one with a number in it: "All 0 candidates are kept"
 * is what the obvious version says about the opening somebody is most likely to
 * archive, and it reads as a bug.
 */
function keptSentence(candidateCount: number | null): string {
  if (candidateCount === null) return 'Everything sent to it is kept.';
  if (candidateCount === 0) return 'No CVs have been sent to it yet.';
  if (candidateCount === 1) return 'Its one candidate and CV are kept.';
  return `All ${candidateCount} candidates and their CVs are kept.`;
}

/** What an archived opening says about itself, and the one way back. */
function ArchivedBanner({ jobId, onRestored }: { jobId: string; onRestored: () => void }) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  const restore = async () => {
    setBusy(true);
    setFailed(null);
    try {
      await restoreJob(jobId);
      // Refetch rather than patch the job in place: the banner disappearing is
      // the same fact as the cards coming back, and both read it from the job.
      onRestored();
    } catch (cause: unknown) {
      setFailed(
        cause instanceof ApiError ? cause.message : 'Could not restore this opening. Try again.',
      );
      setBusy(false);
    }
  };

  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-md border border-line bg-surface-muted px-5 py-4">
      <div className="min-w-0">
        <div className="flex items-center gap-1.5 text-[14px] font-semibold text-ink">
          <Archive size={14} strokeWidth={1.75} aria-hidden /> This opening is archived
        </div>
        <p className="mt-1 text-[13px] text-ink-muted">
          It is out of your jobs list and takes no changes or CVs. Its candidates are all still
          here.
        </p>
        {failed && (
          <p role="alert" className="mt-2 text-[12px] text-reject">
            {failed}
          </p>
        )}
      </div>
      <Button variant="ghost" disabled={busy} onClick={() => void restore()}>
        <RotateCcw size={14} strokeWidth={1.75} aria-hidden /> {busy ? 'Restoring…' : 'Restore'}
      </Button>
    </div>
  );
}

/**
 * What the list is doing, beside the filters.
 *
 * Three different things, and they are not the same sentence: CVs are being
 * watched, the watching gave up, or a poll failed, more rows than one page
 * holds is the pager's to say. Silence would be wrong for all three, the
 * first because a still list looks finished, and the rest because the HR would be reading something
 * out of date without knowing it.
 */
function ListNote({
  applications,
  stats,
}: {
  applications: ApplicationsState;
  stats: ApplicationStats | null;
}) {
  if (applications.status === 'error') {
    return (
      <Note tone="warning">
        {applications.error?.message ?? 'Could not refresh the list.'}{' '}
        <RefreshLink onClick={applications.refresh} />
      </Note>
    );
  }
  if (applications.watching) {
    return <ScreeningProgress stats={stats} />;
  }
  if (applications.gaveUp) {
    return (
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <ScreeningProgress stats={stats} live={false} />
        <Note>
          Still waiting on some CVs. <RefreshLink onClick={applications.refresh} />
        </Note>
      </div>
    );
  }
  return null;
}

/**
 * How far through the batch the screening is.
 *
 * It was a sentence, "Screening in progress, this updates itself", which is
 * true of every second of a five-minute wait and says the same thing at the
 * first CV as at the ninety-ninth. Somebody who has just dropped a folder is
 * asking *how long*, and the only honest answer the page has is how many of
 * them are done.
 *
 * The bar is the same fraction as the number beside it, so neither is load
 * bearing on its own; `role="progressbar"` carries it to a screen reader as a
 * value rather than as a coloured box. It falls back to the sentence while the
 * counts are still on their way, because a bar at 0% would be a claim.
 */
function ScreeningProgress({
  stats,
  live = true,
}: {
  stats: ApplicationStats | null;
  live?: boolean;
}) {
  if (stats === null || stats.total === 0) {
    return (
      <Note>
        {live && <Loader size={12} strokeWidth={2} className="inline animate-spin" />}
        Screening in progress. This page updates itself.
      </Note>
    );
  }

  const done = stats.total - stats.pending;
  const percent = Math.round((done / stats.total) * 100);

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5" role="status">
      {live && (
        <Loader size={12} strokeWidth={2} aria-hidden className="animate-spin text-ink-faint" />
      )}
      <div
        role="progressbar"
        aria-label="Screening progress"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-1.5 w-[140px] overflow-hidden rounded-full bg-surface-active"
      >
        <div
          className="h-full rounded-full bg-primary transition-[width] duration-500 ease-out-quint"
          style={{ width: `${percent}%` }}
        />
      </div>
      <span className="text-[12px] text-ink-muted">
        <span className="font-semibold text-ink tabular-nums">{percent}%</span>{' '}
        <span className="tabular-nums">
          {done} of {stats.total}
        </span>{' '}
        screened
      </span>
    </div>
  );
}

/** The uploaded files that were not CVs, by name, so a real CV misjudged as
 * something else is seen rather than lost. Each one's reason on hover. */
function SkippedNote({ skipped }: { skipped: ApplicationSummary[] }) {
  if (skipped.length === 0) return null;
  return (
    <Note>
      <span>
        {skipped.length === 1
          ? 'Skipped 1 file that was not a CV: '
          : `Skipped ${skipped.length} files that were not CVs: `}
        {skipped.map((file, index) => (
          <span key={file.id}>
            {index > 0 && ', '}
            <span title={file.failureReason ?? undefined} className="font-medium text-ink">
              {file.cvFileName}
            </span>
          </span>
        ))}
        .
      </span>
    </Note>
  );
}

function Note({ children, tone = 'muted' }: { children: ReactNode; tone?: 'muted' | 'warning' }) {
  return (
    <p
      className={cn(
        'flex items-center gap-1.5 text-[12px]',
        tone === 'warning' ? 'text-review' : 'text-ink-muted',
      )}
      role="status"
    >
      {children}
    </p>
  );
}

function RefreshLink({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="cursor-pointer underline underline-offset-2">
      Refresh
    </button>
  );
}
