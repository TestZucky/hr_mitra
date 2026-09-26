import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { MatchRing } from '@/components/ui/MatchRing';
import { Card } from '@/components/ui/Card';
import { LabeledValue } from '@/components/ui/LabeledValue';
import { paths } from '@/routes/paths';
import { cn } from '@/lib/cn';
import type { ApplicationDetail } from '@/types';

/**
 * Years, as somebody would say them.
 *
 * The model works the total out from dates and answers with the arithmetic it
 * did — `6.083333333333333` is what a real CV produced — and printing that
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
 * Who this is, as far as anybody knows.
 *
 * **Everything under the name was read out of the CV by a model** (T16), so
 * every field can be absent and the card says so rather than printing an em
 * dash in a row of facts. The heading over them says where they came from:
 * this is what the file claims, not what the product has established, and the
 * screening card below is the only place a claim is shown with its evidence.
 *
 * **Notice period, CTC and current company are not here.** The design had
 * them; nothing parses them, and a field filled with "—" for every candidate
 * is a promise the product does not keep (T14.4 made the same cut on the list).
 *
 * **The decision is in here, not in a panel of its own.** Moving somebody on
 * is a thing you do *to this person*, and it read as another section of the
 * page when it had its own card and its own heading. It sits at the right-hand
 * end of the name, under the verdict badge, so what the decision currently is
 * and how to change it are one block in one place.
 *
 * One badge, beside the name: the HR's own verdict once there is one, and the
 * engine's until then. Two badges would be two answers to one question, and
 * once a person has decided theirs is the answer.
 */
export function CandidateProfileCard({
  application,
  className,
  decision,
}: {
  application: ApplicationDetail;
  className?: string;
  /** The two buttons, rendered under the match ring. A slot rather than a prop of
   * its own, so this card never has to know what deciding involves. */
  decision?: ReactNode;
}) {
  const { candidate } = application;
  // The file names the row until a model has read it — the same handle the
  // list uses, and usually the candidate's name anyway.
  const name = application.candidateName ?? application.cvFileName;
  // Narrowed to where a candidate moves on to (D23), so the badge cannot be
  // handed a pipeline state that means nothing to an HR (T19.2).
  const verdict =
    application.status === 'TELEPHONIC_ROUND' ||
    application.status === 'SHORTLISTED' ||
    application.status === 'REJECTED'
      ? application.status
      : null;

  const details: [label: string, value: string | null][] = [
    ['Location', candidate.location],
    ['Experience', formatYears(candidate.totalExperienceYears)],
    // The file's name is not one of these: it is what the HR called it, not
    // something read out of the CV, and the resume card below names it anyway.
  ];

  return (
    <Card className={cn('mb-4 p-4 sm:p-6', className)}>
      <div className="mb-5 flex flex-wrap items-start gap-4">
        <Avatar name={name} size="lg" />
        <div className="min-w-[14rem] flex-1">
          {/* The verdict right after the name (T39.5), where it used to head a
              card of its own further down. */}
          <div className="mb-1 flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <h1 className="text-[17px] font-semibold wrap-anywhere text-ink">{name}</h1>
            {verdict !== null ? (
              <Badge status={verdict} />
            ) : (
              application.screening !== null && <Badge status={application.screening.decision} />
            )}
          </div>
          {candidate.currentRole !== null && (
            <div className="text-[13px] text-ink-muted">{candidate.currentRole}</div>
          )}
          <div className="mt-[3px] text-[12px] wrap-anywhere text-ink-subtle">
            {[application.candidateEmail, application.candidatePhoneNumber]
              .filter(Boolean)
              .join(' · ') || 'No contact details were found in the CV'}
          </div>
          {/* No opening for a CV sent from the jobs list that matched none
              (T35.1) — the screening below says why. */}
          <div className="mt-2 text-[12px] text-ink-muted">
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
          </div>
        </div>

        {/* The match ring and the two buttons, stacked at the right-hand end
            of the name. On a phone the whole block wraps under the name rather
            than squeezing the contact details to nothing. */}
        {/* On a phone the ring and the buttons share one row under the name,
            rather than the ring taking a row of its own above them. */}
        <div className="flex shrink-0 flex-col items-end gap-2.5 max-sm:w-full max-sm:flex-row max-sm:items-center max-sm:justify-between">
          {/* The latest screening's match % (T39.3, D17), at the top right of
              the person it is about. Only once there is a screening: an empty
              ring on a CV still being read would look like a result. */}
          {application.screening !== null && (
            <MatchRing percent={application.screening.matchPercent} size="lg" />
          )}
          {decision}
        </div>
      </div>

      <h2 className="mb-3 border-t border-line pt-4 text-[12px] font-medium text-ink-muted">
        From the CV
      </h2>
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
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
