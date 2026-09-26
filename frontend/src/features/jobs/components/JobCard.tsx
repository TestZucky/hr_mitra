import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router';
import { Badge } from '@/components/ui/Badge';
import { ProgressBar } from '@/components/ui/ProgressBar';
import { cn } from '@/lib/cn';
import { getInitials } from '@/lib/format';
import { paths } from '@/routes/paths';
import type { ApplicationStats, Job } from '@/types';

const TILES = ['bg-avatar-1', 'bg-avatar-2', 'bg-avatar-3', 'bg-avatar-4', 'bg-avatar-5'] as const;

/** The opening's initials on a tile, its colour picked from the title so the
 * same opening looks the same on every screen. */
export function JobIcon({ title, className }: { title: string; className?: string }) {
  const sum = [...title].reduce((total, char) => total + char.charCodeAt(0), 0);
  return (
    <span
      aria-hidden
      className={cn(
        'flex size-10 shrink-0 items-center justify-center rounded-control text-[13px] font-semibold text-ink-body',
        TILES[sum % TILES.length],
        className,
      )}
    >
      {getInitials(title)}
    </span>
  );
}

/**
 * One opening as a card: what it is, how many CVs it has, and how far the AI
 * analysis has got with them.
 *
 * **Two bars, both from the opening's stats**: how many of its CVs have been
 * screened, and how many of those passed. There is no bar for the telephonic
 * round — nothing counts it per opening yet, and a bar made up from one page
 * of rows would be a guess drawn as a fact.
 *
 * `stats` is `undefined` while it is on its way and `null` if it failed; a
 * draft has none to show, since it takes no CVs.
 *
 * `layout="row"` puts the counts beside the title and the bars across the
 * width, for the jobs list; the tile stacks them, for the overview's grid.
 */
export function JobCard({
  job,
  stats,
  layout = 'tile',
}: {
  job: Job;
  stats: ApplicationStats | null | undefined;
  layout?: 'tile' | 'row';
}) {
  const meta = [job.location, job.experience].filter(Boolean).join(' · ');
  const isDraft = job.status === 'DRAFT';
  const screened = stats ? stats.total - stats.pending : 0;

  const counts = !isDraft && (
    <dl className="flex shrink-0 gap-6">
      <Count label="Candidates" value={stats?.total} />
      <Count label="Passed" value={stats?.passed} />
    </dl>
  );

  const progress = isDraft ? (
    <p className="text-[12px] leading-[1.6] text-ink-muted">
      Not taking CVs yet — review and publish it to start.
    </p>
  ) : (
    <div className="flex flex-col gap-3">
      <ProgressBar label="AI screening" value={screened} total={stats?.total ?? 0} />
      <ProgressBar
        label="Passed screening"
        value={stats?.passed ?? 0}
        total={screened}
        figure={`${stats?.passed ?? 0} / ${screened}`}
        tone="bg-pass"
      />
    </div>
  );

  const view = (
    <span className="flex shrink-0 items-center gap-1 text-[12.5px] font-medium text-primary">
      View candidates
      <ArrowRight
        size={14}
        strokeWidth={2}
        aria-hidden
        className="transition-transform group-hover:translate-x-0.5"
      />
    </span>
  );

  return (
    <Link
      to={paths.jobDetail(job.id)}
      className="group flex h-full flex-col rounded-md border border-line/70 bg-surface p-5 shadow-sm transition-[box-shadow,border-color] hover:border-line-strong hover:shadow-md"
    >
      <div className="flex items-start gap-3">
        <JobIcon title={job.title} />
        <div className="min-w-0 flex-1">
          <h3 className="text-[14px] leading-[1.35] font-semibold text-ink">{job.title}</h3>
          <p className="mt-0.5 truncate text-[12px] text-ink-muted">
            {meta || job.department || '—'}
          </p>
        </div>
        {layout === 'row' && <div className="max-sm:hidden">{counts}</div>}
        <Badge status={job.status} />
      </div>

      {layout === 'tile' && <div className="mt-4">{counts}</div>}
      {layout === 'row' && <div className="mt-4 sm:hidden">{counts}</div>}

      {layout === 'row' ? (
        <div className="mt-4 flex flex-wrap items-end gap-x-8 gap-y-3">
          <div className="min-w-[220px] flex-1">{progress}</div>
          {view}
        </div>
      ) : (
        <>
          <div className="mt-4 flex-1">{progress}</div>
          <div className="mt-4">{view}</div>
        </>
      )}
    </Link>
  );
}

function Count({ label, value }: { label: string; value: number | undefined }) {
  return (
    // Reversed on screen so the number leads, while the markup keeps the term
    // before its value, which is the order a `dl` has to be in.
    <div className="flex flex-col-reverse">
      <dt className="mt-1 text-[12px] text-ink-muted">{label}</dt>
      <dd className="text-[20px] leading-none font-semibold tracking-[-0.4px] text-ink tabular-nums">
        {value ?? <span className="text-ink-faint">—</span>}
      </dd>
    </div>
  );
}
