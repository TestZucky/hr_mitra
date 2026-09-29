import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { LabeledValue } from '@/components/ui/LabeledValue';
import { MatchRing } from '@/components/ui/MatchRing';
import { ReportButton } from '@/features/feedback/ReportButton';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import type { ApplicationDetail } from '@/types';

/**
 * Years, as somebody would say them.
 *
 * The model works the total out from dates and answers with the arithmetic it
 * did, `6.083333333333333` is what a real CV produced, and printing that
 * would claim a precision nobody has. **It is an upper bound anyway** (T18a.3):
 * a total says how long somebody has worked, not at what, so one decimal is
 * already more than the number can carry.
 */
function formatYears(years: number | null): string | null {
  if (years === null) return null;
  const rounded = Math.round(years * 10) / 10;
  return `${rounded} year${rounded === 1 ? '' : 's'}`;
}

/**
 * Who this is, at the top of their page: the name, where they have got to,
 * and the one line of facts an HR scans for first.
 *
 * **Everything under the name was read out of the CV by a model** (T16), so
 * each fact can be absent and is simply left out of the line rather than
 * printed as an em dash. Notice period, CTC and current company are not here:
 * nothing parses them.
 *
 * One badge, beside the name: the HR's own verdict once there is one, and the
 * engine's until then. Two badges would be two answers to one question.
 */
export function CandidateHeader({
  application,
  actions,
}: {
  application: ApplicationDetail;
  /** Right-hand end: the CV download and the way to get in touch, which is
   * why the email and phone are not printed under the name as well. */
  actions?: ReactNode;
}) {
  const { candidate } = application;
  const name = application.candidateName ?? application.cvFileName;
  const verdict =
    application.status === 'TELEPHONIC_ROUND' ||
    application.status === 'SHORTLISTED' ||
    application.status === 'REJECTED'
      ? application.status
      : null;
  const facts = [
    formatYears(candidate.totalExperienceYears),
    candidate.location,
    candidate.currentRole,
  ].filter(Boolean);

  return (
    <header className="mb-6 flex flex-wrap items-start gap-4">
      <Avatar name={name} size="lg" />
      <div className="min-w-[14rem] flex-1">
        <div className="mb-1 flex flex-wrap items-center gap-x-2.5 gap-y-1">
          <h1 className="text-[22px] leading-[1.25] font-semibold tracking-[-0.5px] wrap-anywhere text-ink">
            {name}
          </h1>
          {verdict !== null ? (
            <Badge status={verdict} />
          ) : (
            application.screening !== null && <Badge status={application.screening.decision} />
          )}
          {application.overriddenAt !== null && (
            <span className="text-[12px] text-ink-muted">Overridden by you</span>
          )}
        </div>
        {facts.length > 0 && <p className="text-[13px] text-ink-muted">{facts.join(' · ')}</p>}
        {/* No opening for a CV sent from the jobs list that matched none
            (T35.1), the screening says why. */}
        <p className="mt-1.5 text-[12px] text-ink-muted">
          {application.job ? (
            <>
              Applying for{' '}
              <Link
                to={paths.jobDetail(application.job.id)}
                className="underline underline-offset-2 hover:text-ink"
              >
                {application.job.title}
              </Link>
            </>
          ) : (
            "Didn't match any of your openings"
          )}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-3 max-sm:w-full max-sm:justify-between">
        {/* Only once there is a screening: an empty ring on a CV still being
            read would look like a result. */}
        {application.screening !== null && (
          <MatchRing percent={application.screening.matchPercent} size="lg" />
        )}
        {actions}
      </div>
    </header>
  );
}

/**
 * What the CV says about the candidate, as read out of it, a claim, not a
 * finding. The screening is where a claim is shown with its evidence.
 */
export function FromTheCvCard({
  application,
  className,
}: {
  application: ApplicationDetail;
  className?: string;
}) {
  const { candidate } = application;
  const details: [label: string, value: string | null][] = [
    ['Location', candidate.location],
    ['Experience', formatYears(candidate.totalExperienceYears)],
    ['Current role', candidate.currentRole],
  ];

  return (
    <Card className={cn('p-4 sm:p-5', className)}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-[13.5px] font-semibold text-ink">From the CV</h2>
        <ReportButton topic="CV_EXTRACTION" subjectId={application.id} className="-my-1" />
      </div>
      <dl className="grid grid-cols-2 gap-4">
        {details.map(([label, value]) => (
          <LabeledValue
            key={label}
            label={label}
            className={value === null ? 'text-ink-subtle' : undefined}
          >
            {value ?? 'Not stated'}
          </LabeledValue>
        ))}
      </dl>

      {candidate.skills.length > 0 && (
        <div className="mt-4">
          <h3 className="text-[11px] tracking-[0.4px] text-ink-subtle uppercase">Skills</h3>
          <ul className="mt-1.5 flex flex-wrap gap-1.5">
            {candidate.skills.map((skill) => (
              <li
                key={skill}
                className="rounded-sm bg-surface-muted px-2 py-0.5 text-[12px] text-ink-body"
              >
                {skill}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
