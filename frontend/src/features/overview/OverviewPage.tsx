import {
  ArrowRight,
  Check,
  ChevronRight,
  FileWarning,
  Gauge,
  Phone,
  PhoneMissed,
  PhoneOff,
  Plus,
  Sparkles,
  TriangleAlert,
  UserCheck,
  UserSearch,
  type LucideIcon,
} from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { Avatar } from '@/components/ui/Avatar';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { useAuth } from '@/features/auth/useAuth';
import { JobCard } from '@/features/jobs/components/JobCard';
import { useJobsStats } from '@/features/jobs/useJobsStats';
import { leftOf, runningLow, useFreePlan, usedUp } from '@/features/plan/useFreePlan';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import { markAttentionDone } from '@/features/candidates/api';
import type { AttentionCounts, CandidateSummary, FreePlan } from '@/types';
import { activityOf } from './activity';
import { ATTENTION_PILE, ATTENTION_QUERIES, useOverview, type Overview } from './useOverview';

/**
 * Home once signed in: what is waiting on the HR, how each open opening is
 * doing, and who arrived last.
 *
 * The attention counts are the API's own, exact and across every opening still
 * in use; the
 * cards and the list below are built from the endpoints the other screens use.
 */
export function OverviewPage() {
  const { user } = useAuth();
  const { overview, status, error, retry } = useOverview();
  const stats = useJobsStats(overview?.openJobs.map((job) => job.id) ?? []);
  const firstName = user?.name.split(' ')[0];
  const { freePlan } = useFreePlan();

  return (
    <div className="mx-auto max-w-[1180px] p-4 sm:p-6 lg:px-10 lg:pt-4 lg:pb-10">
      <header className="mb-6">
        <h1 className="text-[24px] leading-[1.2] font-semibold tracking-[-0.6px] text-ink">
          {greeting(new Date())}
          {firstName ? `, ${firstName}` : ''}
        </h1>
        <p className="mt-1.5 text-[13px] text-ink-muted">
          Here&apos;s what&apos;s happening with your hiring today.
        </p>
      </header>

      <FreePlanNotice freePlan={freePlan} />

      {status === 'loading' && (
        <Card className="p-14 text-center text-[14px] text-ink-muted">Loading your overview…</Card>
      )}

      {status === 'error' && (
        <Card>
          <EmptyState
            icon={TriangleAlert}
            title="Could not load your overview"
            subtitle={error?.message ?? ''}
            action={
              <Button variant="ghost" onClick={retry}>
                Try again
              </Button>
            }
          />
        </Card>
      )}

      {overview && (
        <div className="flex flex-col gap-8">
          <Attention overview={overview} />

          <section aria-labelledby="your-jobs">
            <SectionHeading
              id="your-jobs"
              title="Your open jobs"
              to={paths.jobs}
              link="View all jobs"
            />
            {overview.openJobs.length === 0 ? (
              <Card className="flex flex-wrap items-center justify-between gap-3 p-5">
                <p className="text-[13px] text-ink-muted">
                  No opening is taking CVs right now. Publish one to start screening.
                </p>
                <Link to={paths.createJob} className={buttonStyles()}>
                  <Plus size={15} strokeWidth={2} /> Create opening
                </Link>
              </Card>
            ) : (
              <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {overview.openJobs.map((job) => (
                  <li key={job.id} className="min-w-0">
                    <JobCard job={job} stats={stats[job.id]} />
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="recent">
            <SectionHeading
              id="recent"
              title="Recent activity"
              to={paths.candidates}
              link="View all"
            />
            <RecentActivity candidates={overview.recent} />
          </section>
        </div>
      )}
    </div>
  );
}

type Limit = keyof FreePlan;

/** What each limit is called, and what the HR loses once it is used up: said
 * as it will be ("once they are used") and as it is ("now"). */
const LIMITS: { key: Limit; noun: string; soon: string; now: string }[] = [
  {
    key: 'cvs',
    noun: 'CVs',
    soon: 'Once they are used, new CVs will not be uploaded.',
    now: 'New CVs will not be uploaded. Everything already screened is still here.',
  },
  {
    key: 'jobs',
    noun: 'job openings',
    soon: 'Once they are used, you cannot create another opening.',
    now: 'You cannot create another opening. The ones you have keep working.',
  },
  {
    key: 'aiPhoneScreens',
    noun: 'AI phone screens',
    soon: 'After that, candidates who reach the telephonic round get no AI call and you will need to call them yourself.',
    now: 'Candidates who reach the telephonic round now get no AI call, so you will need to call them yourself.',
  },
];

/**
 * The free plan's limits that are running low or used up, before one of them
 * refuses something. AI phone screens matter most here: a candidate who passes
 * the bar is moved on by the worker, with nobody clicking, so past the limit
 * they reach the telephonic round with no call and this is the only place that
 * says so before the HR goes looking. Not dismissible, it stays true until it
 * is not.
 */
function FreePlanNotice({ freePlan }: { freePlan: FreePlan | null }) {
  if (freePlan === null) return null;
  const low = LIMITS.filter(({ key }) => runningLow(freePlan[key]));
  if (low.length === 0) return null;

  return (
    <div
      role="status"
      className="mb-6 flex flex-col gap-3 rounded-md border border-review-line bg-review-tint p-4 text-[13px] leading-[1.6] sm:flex-row sm:items-center"
    >
      <Gauge size={16} strokeWidth={2} className="hidden shrink-0 text-review sm:block" />
      <ul className="min-w-0 flex-1 space-y-2">
        {low.map(({ key, noun, soon, now }) => {
          const limit = freePlan[key];
          const gone = usedUp(limit);
          return (
            <li key={key}>
              <p className="font-medium text-ink">
                {gone
                  ? `All ${limit.allowance} free ${noun} are used`
                  : `${leftOf(limit)} of ${limit.allowance} free ${noun} left`}
              </p>
              <p className="mt-0.5 text-ink-body">{gone ? now : soon}</p>
            </li>
          );
        })}
      </ul>
      <Link
        to={`${paths.contact}?topic=BILLING`}
        className={cn(buttonStyles({ variant: 'ghost' }), 'shrink-0 self-start sm:self-auto')}
      >
        Ask about a paid plan
      </Link>
    </div>
  );
}

function greeting(now: Date): string {
  const hour = now.getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';
  return 'Good evening';
}

function SectionHeading({
  id,
  title,
  to,
  link,
}: {
  id: string;
  title: string;
  to: string;
  link: string;
}) {
  return (
    <div className="mb-3 flex items-center justify-between gap-3">
      <h2 id={id} className="text-[16px] font-semibold tracking-[-0.2px] text-ink">
        {title}
      </h2>
      <Link
        to={to}
        className="flex items-center gap-1 text-[12.5px] font-medium text-primary hover:text-primary-hover touch:min-h-11"
      >
        {link} <ArrowRight size={14} strokeWidth={2} aria-hidden />
      </Link>
    </div>
  );
}

interface AttentionItem {
  pile: keyof AttentionCounts;
  count: number;
  icon: LucideIcon;
  /** The sentence, given whether the count is one. */
  title: (count: number, one: boolean) => string;
  detail: string;
  to: string;
  action: string;
}

/** Enough columns for every card on one or two rows, and no empty third of a
 * row for two. Written out because Tailwind only sees whole class names. */
const COLUMNS: Record<number, string> = {
  1: 'md:grid-cols-1',
  2: 'md:grid-cols-2',
  3: 'md:grid-cols-3',
  4: 'md:grid-cols-2',
  5: 'md:grid-cols-2 lg:grid-cols-3',
  6: 'md:grid-cols-2 lg:grid-cols-3',
};

/** Where each card's button goes: the candidates list, narrowed the same way
 * the count was. */
function candidatesWith(query: Record<string, string | boolean>): string {
  const params = Object.entries(query).map(([key, value]) => [key, String(value)]);
  return `${paths.candidates}?${new URLSearchParams(params).toString()}`;
}

/**
 * The piles that wait on the HR and nobody else, most pressing first. A
 * candidate still waiting to take the voice interview is not one: nothing
 * needs doing until the call is scored or the link runs out. A pile of none
 * is left out, so the heading's count and the cards under it always agree.
 */
function Attention({ overview }: { overview: Overview }) {
  const { attention } = overview;
  // Piles marked done here, left out until the overview is next loaded, when
  // the counts come back without them anyway.
  const [done, setDone] = useState<ReadonlySet<keyof AttentionCounts>>(new Set());
  const [marking, setMarking] = useState<keyof AttentionCounts | null>(null);
  const [failed, setFailed] = useState<keyof AttentionCounts | null>(null);

  const markDone = (pile: keyof AttentionCounts) => {
    setMarking(pile);
    setFailed(null);
    markAttentionDone(ATTENTION_PILE[pile])
      .then(() => setDone((previous) => new Set(previous).add(pile)))
      .catch(() => setFailed(pile))
      .finally(() => setMarking(null));
  };

  const piles: AttentionItem[] = [
    {
      pile: 'interviewsToDecide',
      count: attention.interviewsToDecide,
      icon: Phone,
      title: (count, one) =>
        `${count} interview${one ? '' : 's'} need${one ? 's' : ''} your decision`,
      detail: 'The AI voice interview could not decide. Listen and choose.',
      to: candidatesWith(ATTENTION_QUERIES.interviewsToDecide),
      action: 'Decide',
    },
    {
      pile: 'toReview',
      count: attention.toReview,
      icon: UserSearch,
      title: (count, one) =>
        `${count} candidate${one ? '' : 's'} need${one ? 's' : ''} your review`,
      detail: 'The AI analysis could not decide. Your call.',
      to: candidatesWith(ATTENTION_QUERIES.toReview),
      action: 'Review candidates',
    },
    {
      pile: 'expiredInterviews',
      count: attention.expiredInterviews,
      icon: PhoneMissed,
      title: (count, one) => `${count} interview link${one ? '' : 's'} expired`,
      detail: 'The candidate never finished the call. Resend the link or decide.',
      to: candidatesWith(ATTENTION_QUERIES.expiredInterviews),
      action: 'See candidates',
    },
    {
      pile: 'noAiCall',
      count: attention.noAiCall,
      icon: PhoneOff,
      title: (count, one) => `${count} candidate${one ? '' : 's'} got no AI call`,
      detail:
        'They reached the telephonic round without an AI interview link. Call them, or send one.',
      to: candidatesWith(ATTENTION_QUERIES.noAiCall),
      action: 'See candidates',
    },
    {
      pile: 'unreadable',
      count: attention.unreadable,
      icon: FileWarning,
      title: (count, one) => `${count} CV${one ? '' : 's'} could not be read`,
      detail: 'Try the AI analysis again from the candidate page.',
      to: candidatesWith(ATTENTION_QUERIES.unreadable),
      action: 'See CVs',
    },
    {
      pile: 'shortlisted',
      count: attention.shortlisted,
      icon: UserCheck,
      title: (count) => `${count} shortlisted`,
      detail: 'Passed every round. Time to schedule them in.',
      to: candidatesWith(ATTENTION_QUERIES.shortlisted),
      action: 'See candidates',
    },
  ];
  const items = piles.filter((item) => item.count > 0 && !done.has(item.pile));

  if (items.length === 0) {
    return (
      <div className="flex items-center gap-2.5 rounded-lg border border-primary-line/70 bg-primary-tint/60 px-5 py-4 text-[13.5px] text-primary">
        <Sparkles size={16} strokeWidth={1.75} aria-hidden />
        Nothing needs you right now. New CVs are screened as they arrive.
      </div>
    );
  }

  return (
    <section
      aria-labelledby="attention"
      className="rounded-lg border border-primary-line/70 bg-primary-tint/60 p-4 sm:p-5"
    >
      <h2
        id="attention"
        className="mb-3.5 flex items-center gap-2 text-[14px] font-semibold text-primary"
      >
        <Sparkles size={16} strokeWidth={1.75} aria-hidden />
        {items.length === 1 ? '1 thing needs' : `${items.length} things need`} your attention
      </h2>
      <ul className={cn('grid gap-3', COLUMNS[items.length])}>
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <li
              key={item.pile}
              className="flex flex-col rounded-md border border-line/70 bg-surface p-4 shadow-xs"
            >
              <div className="mb-4 flex items-start gap-2.5">
                <span className="flex size-8 shrink-0 items-center justify-center rounded-control bg-primary-tint text-primary">
                  <Icon size={16} strokeWidth={1.75} aria-hidden />
                </span>
                <div className="min-w-0">
                  <p className="text-[13.5px] font-semibold text-ink">
                    {item.title(item.count, item.count === 1)}
                  </p>
                  <p className="mt-0.5 text-[12px] leading-[1.5] text-ink-muted">{item.detail}</p>
                </div>
              </div>
              {/* `mt-auto`: the buttons line up along the bottom whichever
                  card's sentence wraps to a second line. */}
              <div className="mt-auto flex flex-wrap items-center gap-2">
                <Link to={item.to} className={buttonStyles({ variant: 'primary', size: 'sm' })}>
                  {item.action} <ArrowRight size={13} strokeWidth={2} aria-hidden />
                </Link>
                {/* Dealt with, or seen: everyone in the pile now stops
                    counting here until they move into another one. */}
                <Button
                  variant="quiet"
                  size="sm"
                  disabled={marking !== null}
                  onClick={() => markDone(item.pile)}
                >
                  <Check size={13} strokeWidth={2} aria-hidden />
                  {marking === item.pile ? 'Marking…' : 'Mark as done'}
                </Button>
              </div>
              {failed === item.pile && (
                <p role="alert" className="mt-2 text-[12px] text-reject">
                  Could not mark this as done. Try again.
                </p>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/**
 * The latest candidates as a feed: who, what last happened to them, and for
 * which opening. The avatar carries the event's icon, so the column can be
 * scanned by kind without reading a word.
 */
function RecentActivity({ candidates }: { candidates: CandidateSummary[] }) {
  const navigate = useNavigate();

  if (candidates.length === 0) {
    return (
      <Card className="p-5 text-[13px] text-ink-muted">
        Nothing yet. CVs you add on the jobs page show up here as they are screened.
      </Card>
    );
  }

  return (
    <Card className="divide-y divide-line-soft overflow-hidden">
      {candidates.map((candidate) => {
        const name = candidate.candidateName ?? candidate.cvFileName;
        const { icon: Icon, text, tone } = activityOf(candidate);
        return (
          <button
            key={candidate.id}
            type="button"
            onClick={() => navigate(paths.application(candidate.id))}
            className="flex w-full cursor-pointer items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-surface-muted sm:px-5"
          >
            <span className="relative shrink-0">
              <Avatar name={name} size="md" />
              <span
                aria-hidden
                className={cn(
                  'absolute -right-1 -bottom-1 flex size-[18px] items-center justify-center rounded-full ring-2 ring-surface',
                  tone,
                )}
              >
                <Icon size={10} strokeWidth={2.25} />
              </span>
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-[13.5px] font-medium text-ink">{name}</div>
              <div className="truncate text-[12px] text-ink-muted">{text}</div>
            </div>
            <span className="max-w-[40%] truncate text-right text-[12px] text-ink-subtle max-sm:hidden">
              {candidate.job?.title ?? "Didn't match any opening"}
            </span>
            <ChevronRight size={16} strokeWidth={1.75} aria-hidden className="text-ink-faint" />
          </button>
        );
      })}
    </Card>
  );
}
