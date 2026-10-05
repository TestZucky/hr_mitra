import { FileWarning, Loader, RotateCw, SearchX, TriangleAlert } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link, useParams, useSearchParams } from 'react-router';
import { BackButton } from '@/components/ui/BackButton';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { Tabs } from '@/components/ui/Tabs';
import { useFreePlan } from '@/features/plan/useFreePlan';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import type { ApplicationDetail } from '@/types';
import { NO_OPENING, retryScreening } from './api';
import { CandidateHeader, FromTheCvCard } from './components/CandidateProfileCard';
import { ContactButton, ContactCard } from './components/ContactCard';
import { DecisionPanel } from './components/DecisionPanel';
import { DeleteCandidateButton } from './components/DeleteCandidateButton';
import { DownloadCvButton } from './components/DownloadCvButton';
import { InterviewCard } from './components/InterviewCard';
import { InterviewDigestCard } from './components/InterviewDigestCard';
import { InterviewPhotosCard } from './components/InterviewPhotosCard';
import { PrescreenQuestionsCard } from './components/PrescreenQuestionsCard';
import { RecommendationCard } from './components/RecommendationCard';
import { ScoreBreakdownList } from './components/ScoreBreakdownList';
import { ScreeningHistoryCard } from './components/ScreeningHistoryCard';
import { ScreeningSummaryCard } from './components/ScreeningSummaryCard';
import { nextSteps } from './nextSteps';
import { useApplication, type ApplicationState } from './useApplication';
import { useInterview } from './useInterview';

/**
 * One candidate, on what the API knows about them.
 *
 * **Reached by application id alone**, because `GET /applications/{id}` is:
 * the opening comes back with the answer, so there is no second id in the
 * address to be wrong. Until it arrives the way back is the jobs list, and
 * after it the opening itself.
 *
 * **Every panel here is fed by that one response.** The AI phone screen was on
 * this page as a fixture and is not back until T26: a control that looks live
 * and does nothing is worse than one that is not there yet.
 */
export function CandidateDetailPage() {
  const { applicationId = '' } = useParams();
  const state = useApplication(applicationId);
  const { application } = state;
  // Read here rather than by the interview section alone: the decision
  // buttons wait on its result (D21), and the two must agree.
  const interview = useInterview(applicationId);
  const { freePlan, refresh: refreshFreePlan } = useFreePlan();
  const interviewAllowance = freePlan?.aiPhoneScreens ?? null;
  const [requestedTab, setTab] = useTabParam();

  // Only when there is nothing to show. A refresh, after a decision conflict,
  // or from the note above, keeps the candidate on screen and updates
  // underneath, rather than throwing the page away and losing what was said.
  if (state.status === 'loading' && application === null) {
    return (
      <Shell>
        <div className="py-12 text-center text-[14px] text-ink-muted">Loading candidate…</div>
      </Shell>
    );
  }

  // A 404 means the CV is not the caller's or never existed, the API answers
  // the same either way, deliberately. Said out loud rather than redirected
  // away, which leaves somebody who followed a stale link wondering what they
  // clicked.
  if (state.isMissing) {
    return (
      <Shell>
        <EmptyState
          icon={SearchX}
          title="That candidate is not here"
          subtitle="The CV may have been deleted, or the link may belong to another account."
        />
        <div className="flex justify-center">
          <Link to={paths.jobs} className={buttonStyles({ variant: 'ghost' })}>
            Back to jobs
          </Link>
        </div>
      </Shell>
    );
  }

  // Only when there is nothing to show. A poll that fails while the CV is on
  // screen leaves it there and says so above it, throwing away what the HR is
  // reading because one request timed out would be the wrong trade.
  if (application === null) {
    return (
      <Shell>
        <EmptyState
          icon={TriangleAlert}
          title="Could not load this candidate"
          subtitle={state.error?.message ?? 'Something went wrong.'}
        />
        <div className="flex justify-center">
          <Button variant="ghost" onClick={state.refresh}>
            Try again
          </Button>
        </div>
        {state.error?.traceId && (
          <div className="mt-3 text-center text-[11px] text-ink-faint">
            Reference: <span className="font-mono">{state.error.traceId}</span>
          </div>
        )}
      </Shell>
    );
  }

  const name = application.candidateName ?? application.cvFileName;
  // Where this CV lives: its opening, or, for one sent from the jobs list that
  // matched none (T35.1), the candidates list narrowed to those (T37).
  const home = application.job
    ? { to: paths.jobDetail(application.job.id), title: application.job.title }
    : { to: `${paths.candidates}?opening=${NO_OPENING}`, title: "Didn't match any opening" };

  const failed = application.status === 'FAILED';
  const hasInterview = ['TELEPHONIC_ROUND', 'SHORTLISTED', 'REJECTED'].includes(application.status);
  // After the findings: what to ask on the first call. Only once the
  // screening has finished, the questions lean on what it left open, and
  // only for a CV that is in an opening.
  const hasQuestions = application.job !== null && !inFlight(application);
  const tabs: { value: CandidateTab; label: string }[] = [
    { value: 'overview', label: 'Overview' },
    ...(failed ? [] : [{ value: 'screening' as const, label: 'CV screening' }]),
    ...(hasInterview ? [{ value: 'telephonic' as const, label: 'Telephonic round' }] : []),
    ...(hasQuestions ? [{ value: 'questions' as const, label: 'Pre-screen questions' }] : []),
    ...(application.history.length > 1 ? [{ value: 'history' as const, label: 'History' }] : []),
  ];
  // A tab in the address that this candidate does not have, a link from
  // before they moved on, falls back to the overview rather than a blank.
  const tab = tabs.some((each) => each.value === requestedTab) ? requestedTab : 'overview';
  // The next step belongs at the foot of the page, and only while there is
  // one to take: not before the AI analysis has finished, and not where
  // nothing is offered (a PASS already moved on, a REJECT, the last step).
  // Their latest AI interview failed them, which the HR may overrule.
  const interviewFailed =
    interview.interview?.status === 'COMPLETED' && interview.interview.result === 'FAIL';
  const deciding = !inFlight(application) && nextSteps(application, interviewFailed).length > 0;

  return (
    <div className="mx-auto max-w-[1180px] p-4 sm:p-6 lg:px-10 lg:pt-4 lg:pb-10">
      <div className="mb-5 flex items-center gap-2">
        <BackButton to={home.to} label={`Back to ${home.title}`} />
        <nav
          aria-label="Breadcrumb"
          className="flex min-w-0 items-center text-[13px] whitespace-nowrap text-ink-muted"
        >
          <Link
            to={paths.jobs}
            className="text-ink-subtle hover:text-ink-muted touch:-mx-[7px] touch:px-[7px] touch:py-3"
          >
            Jobs
          </Link>
          <span aria-hidden="true" className="whitespace-pre">
            {' / '}
          </span>
          <Link
            to={home.to}
            className="min-w-12 shrink-[99] truncate text-ink-subtle hover:text-ink-muted touch:py-3"
          >
            {home.title}
          </Link>
          <span aria-hidden="true" className="whitespace-pre">
            {' / '}
          </span>
          <span aria-current="page" className="truncate text-ink">
            {name}
          </span>
        </nav>
      </div>

      <PageNote state={state} />

      <CandidateHeader
        application={application}
        actions={
          <div className="flex items-start gap-2">
            <DownloadCvButton applicationId={application.id} fileName={application.cvFileName} />
            <ContactButton application={application} />
            {/* Not while the worker has the CV: the server refuses then. */}
            {!inFlight(application) && (
              <DeleteCandidateButton applicationId={application.id} name={name} backTo={home.to} />
            )}
          </div>
        }
      />

      <Tabs
        label="Candidate sections"
        className="mb-5"
        tabs={tabs}
        value={tab}
        onChange={(next) => setTab(next === 'overview' ? '' : next)}
      />

      {tab === 'overview' && (
        <div className="grid items-start gap-4 lg:grid-cols-5">
          <div className="flex min-w-0 flex-col gap-4 lg:col-span-3">
            {failed ? (
              <UnreadableCvCard
                applicationId={application.id}
                reason={application.failureReason}
                onRetried={state.refresh}
              />
            ) : application.screening === null ? (
              <ScreeningSummaryCard screening={null} />
            ) : (
              <>
                <RecommendationCard
                  applicationId={application.id}
                  status={application.status}
                  screening={application.screening}
                  onSeeAll={() => setTab('screening')}
                />
                {application.screening.scoreBreakdown && (
                  <ScoreBreakdownList breakdown={application.screening.scoreBreakdown} />
                )}
              </>
            )}
          </div>
          <div className="flex min-w-0 flex-col gap-4 lg:col-span-2">
            {hasInterview && (
              <InterviewDigestCard
                state={interview}
                status={application.status}
                onOpen={() => setTab('telephonic')}
              />
            )}
            {/* Who took the call, beside what the CV says (2026-09-29). */}
            {!!interview.interview?.photoCount && (
              <InterviewPhotosCard
                applicationId={application.id}
                count={interview.interview.photoCount}
              />
            )}
            <ContactCard application={application} />
            <FromTheCvCard application={application} />
          </div>
        </div>
      )}
      {tab === 'screening' && (
        <ScreeningSummaryCard screening={application.screening} applicationId={application.id} />
      )}
      {/* The telephonic round (D21), once the candidate is in it or past it. */}
      {tab === 'telephonic' && (
        <InterviewCard
          applicationId={application.id}
          applicationStatus={application.status}
          state={interview}
          allowance={interviewAllowance}
          canSend={application.status === 'TELEPHONIC_ROUND' && !!application.candidateEmail}
          onSent={refreshFreePlan}
        />
      )}
      {tab === 'questions' && (
        <PrescreenQuestionsCard
          applicationId={application.id}
          questions={application.prescreenQuestions}
          onWritten={state.apply}
        />
      )}
      {tab === 'history' && <ScreeningHistoryCard runs={application.history} />}

      {/* Your decision, pinned to the foot of the screen so it is in reach
          from every tab, the AI analysis is advice, this is what counts. */}
      {deciding && (
        <div className="sticky bottom-0 z-10 -mx-4 mt-6 border-t border-line bg-canvas/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6 lg:-mx-10 lg:px-10">
          <DecisionPanel
            application={application}
            onDecided={state.apply}
            onStale={state.refresh}
            interviewAllowance={interviewAllowance}
            awaitingInterview={
              interview.status !== 'ready' || !!interview.interview?.awaitingResult
            }
            unusedLink={interview.interview?.status === 'INVITED'}
            interviewFailed={interviewFailed}
            bare
          />
        </div>
      )}
    </div>
  );
}

type CandidateTab = 'overview' | 'screening' | 'telephonic' | 'questions' | 'history';

const CANDIDATE_TABS: readonly CandidateTab[] = [
  'overview',
  'screening',
  'telephonic',
  'questions',
  'history',
];

/** Which tab is open, in the address so a reload or a shared link keeps it. */
function useTabParam(): [CandidateTab, (tab: CandidateTab | '') => void] {
  const [params, setParams] = useSearchParams();
  const tab = CANDIDATE_TABS.find((each) => each === params.get('tab')) ?? 'overview';
  const set = (next: CandidateTab | '') => {
    const updated = new URLSearchParams(params);
    if (next) updated.set('tab', next);
    else updated.delete('tab');
    setParams(updated, { replace: true });
  };
  return [tab, set];
}

/** The worker still has this CV, so there is no screening to write from yet. */
function inFlight(application: ApplicationDetail): boolean {
  return application.status === 'UPLOADED' || application.status === 'PROCESSING';
}

/** The page's own chrome, so every state keeps the way back. Before the answer
 * arrives the opening is unknown, it comes back *with* the candidate, so the
 * way back is the list of openings. */
function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="mx-auto max-w-[940px] p-4 sm:p-6 lg:p-10">
      <div className="mb-6 flex items-start gap-3">
        <BackButton to={paths.jobs} label="Back to jobs" className="mt-0.5" />
      </div>
      {children}
    </div>
  );
}

/**
 * What the page is doing, above the candidate.
 *
 * Three things, and they are not the same sentence: the CV is being screened
 * and this updates itself, the watching gave up, or a refresh failed. Silence
 * would be wrong for all three, the first because a still page looks
 * finished, and the rest because the HR would be reading something out of date
 * without knowing it.
 */
function PageNote({ state }: { state: ApplicationState }) {
  if (state.status === 'error') {
    return (
      <Note tone="warning">
        {state.error?.message ?? 'Could not refresh this candidate.'}{' '}
        <RefreshLink onClick={state.refresh} />
      </Note>
    );
  }
  if (state.watching) {
    return (
      <Note>
        <Loader size={12} strokeWidth={2} className="inline animate-spin" /> Screening in progress.
        This updates itself.
      </Note>
    );
  }
  if (state.gaveUp) {
    return (
      <Note>
        Still waiting on this CV. <RefreshLink onClick={state.refresh} />
      </Note>
    );
  }
  return null;
}

function Note({ children, tone = 'muted' }: { children: ReactNode; tone?: 'muted' | 'warning' }) {
  return (
    <p
      className={cn(
        'mb-3 flex items-center gap-1.5 text-[12px]',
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

/**
 * A CV nothing could read.
 *
 * In place of the screening card rather than beside it: there is no screening
 * and there never will be for this file, and the card's empty state says
 * "screening in progress", which would be a lie that never resolves. The
 * worker's reason is written for the HR to act on, "the PDF has no text in
 * it", so it is the whole of what this says.
 */
/**
 * A CV the AI analysis could not finish, and the way to run it again. **Always
 * offered**: the reason may be the file (no text in it) or may have passed
 * (the model not answering), and the HR is the one who can tell, a retry that
 * fails the same way says so again, which costs one click.
 */
function UnreadableCvCard({
  applicationId,
  reason,
  onRetried,
}: {
  applicationId: string;
  reason: string | null;
  onRetried: () => void;
}) {
  const [retrying, setRetrying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const retry = () => {
    setRetrying(true);
    setError(null);
    retryScreening(applicationId)
      // Asked again rather than applied: the answer is the list's summary, and
      // the page reads the whole candidate, whose polling picks up from here.
      .then(onRetried)
      .catch((cause: unknown) =>
        setError(cause instanceof ApiError ? cause.message : 'Something went wrong.'),
      )
      .finally(() => setRetrying(false));
  };

  return (
    <Card className="mb-4 p-6 text-center">
      <FileWarning size={24} strokeWidth={1.5} className="mx-auto mb-2 text-review" />
      <div className="text-[13px] font-medium text-ink">This CV could not be read</div>
      <p className="mx-auto mt-1 max-w-[420px] text-[12px] leading-[1.6] text-ink-muted">
        {reason ?? 'The file could not be opened, so nothing has been screened against it.'}
      </p>
      <p className="mt-2 text-[12px] text-ink-subtle">
        The file is still here. Download it below and read it yourself.
      </p>
      <Button className="mt-4" onClick={retry} disabled={retrying}>
        {retrying ? (
          <Loader size={14} strokeWidth={2} className="animate-spin" />
        ) : (
          <RotateCw size={14} strokeWidth={2} />
        )}
        Retry AI analysis
      </Button>
      {error && (
        <p role="alert" className="mt-2 text-[12px] text-reject">
          {error}
        </p>
      )}
    </Card>
  );
}
