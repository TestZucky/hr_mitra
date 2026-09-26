import { Loader, SearchX, Users } from 'lucide-react';
import { useNavigate } from 'react-router';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { EmptyState } from '@/components/ui/EmptyState';
import { MatchRing } from '@/components/ui/MatchRing';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import type { ApplicationSummary, CandidateSummary } from '@/types';

/**
 * The CVs sent to an opening, as the API has them.
 *
 * **Every column is something the API actually sends.** The design came with
 * experience, location, notice period and a score; none of those is on
 * `GET /jobs/{id}/applications`, and two of them are not anywhere yet —
 * experience and location are read out of the CV by T16, and the headline score
 * is the thing T14.5 removes on purpose. A column filled with an em dash for
 * every row is a promise the product does not keep.
 *
 * **A row names itself by the file until somebody parses it.** `candidateName`
 * arrives with T16; before that `cvFileName` is the only handle the HR has, and
 * it is usually the candidate's name anyway.
 *
 * **Rows open the candidate**, the same way an opening's row opens the
 * opening. Every one of them, including a CV nothing could read: the page is
 * where the reason for that is written out, and a row that refused to open
 * would be the one the HR most wants to look at.
 *
 * **The verdict carries its reason, and the % its bar**, because the two are
 * separate answers (D17) and side by side they can look contradictory: a
 * REJECT at 62% is a hard rule that failed, a REVIEW at 47% is a CV that left
 * something open. A REJECT shows no % at all — nothing about it reads the %,
 * so a ring there would only invite the question.
 */

// "Match" beside "Screening": the % (T39.3, D17) reads as a detail of the
// decision, not as a ranking of its own.
const HEADERS = ['Candidate', 'Email', 'Phone', 'Match', 'Screening'];
// With the opening each row is in, for the list across openings (T37).
const HEADERS_WITH_OPENING = ['Candidate', 'Opening', 'Email', 'Phone', 'Match', 'Screening'];

/** What a row says when nothing has decided anything about it yet. The status
 * is the API's, the words are the HR's. */
const PROGRESS: Record<string, string> = {
  UPLOADED: 'Waiting to be screened',
  PROCESSING: 'Screening…',
  SCREENED: 'Screened',
  FAILED: 'Could not be read',
  SHORTLISTED: 'Shortlisted',
  REJECTED: 'Rejected',
};

type CandidatesTableProps = {
  /** Whether the list has been narrowed. An empty list means two different
   * things — nothing sent yet, or nothing matching — and only one of them is
   * solved by uploading a CV. */
  isFiltered?: boolean;
  /** The opening's strictness bar (T39.2), to mark the rows under it. Only on
   * one opening's list: across openings every row has its own. */
  bar?: number;
} & (
  | { applications: ApplicationSummary[]; withOpening?: false }
  /** Rows from across openings, with a column saying which one each is in. */
  | { applications: CandidateSummary[]; withOpening: true }
);

export function CandidatesTable(props: CandidatesTableProps) {
  const { applications, isFiltered = false, bar } = props;
  const navigate = useNavigate();
  const headers = props.withOpening ? HEADERS_WITH_OPENING : HEADERS;

  return (
    <Table headers={headers}>
      {applications.length === 0 && (
        <TableMessageRow colSpan={headers.length}>
          {isFiltered ? (
            <EmptyState
              icon={SearchX}
              title="No candidates match these filters"
              subtitle="Try a different decision or stage."
            />
          ) : (
            <EmptyState
              icon={Users}
              title="No candidates yet"
              subtitle="Upload CVs above to start screening candidates for this role."
            />
          )}
        </TableMessageRow>
      )}
      {applications.map((application) => (
        <TableRow
          key={application.id}
          onActivate={() => navigate(paths.application(application.id))}
        >
          <TableCell>
            <div className="flex items-center gap-2">
              <Avatar name={application.candidateName ?? application.cvFileName} />
              <div className="min-w-0">
                <div className="font-medium break-all">
                  {application.candidateName ?? application.cvFileName}
                </div>
                {/* Only once there is a name, so the file is not printed twice. */}
                {application.candidateName !== null && (
                  <div className="text-[12px] break-all text-ink-muted">
                    {application.cvFileName}
                  </div>
                )}
              </div>
            </div>
          </TableCell>
          {props.withOpening && (
            <TableCell label="Opening" className="text-ink-muted">
              {(application as CandidateSummary).job?.title ?? (
                <span className="text-ink-subtle">Didn&apos;t match any opening</span>
              )}
            </TableCell>
          )}
          <TableCell label="Email" className="break-all text-ink-muted">
            {application.candidateEmail ?? <Unknown />}
          </TableCell>
          <TableCell label="Phone" className="text-ink-muted">
            {application.candidatePhoneNumber ?? <Unknown />}
          </TableCell>
          <TableCell label="Match">
            <Match application={application} bar={bar} />
          </TableCell>
          <TableCell label="Screening">
            <Screening application={application} />
          </TableCell>
        </TableRow>
      ))}
    </Table>
  );
}

/** Not "none": these are read out of the CV and a blank one is a CV nobody has
 * read yet, which is a different thing from a candidate with no phone. */
function Unknown() {
  return <span className="text-ink-subtle">—</span>;
}

/** Whether a person has decided, which is what the row shows once they have. */
function decidedByHr(
  application: ApplicationSummary,
): application is ApplicationSummary & { status: 'SHORTLISTED' | 'REJECTED' } {
  return application.status === 'SHORTLISTED' || application.status === 'REJECTED';
}

function Match({ application, bar }: { application: ApplicationSummary; bar?: number }) {
  if (application.decision === 'REJECT' && !decidedByHr(application)) return <Unknown />;

  const { matchPercent } = application;
  const below = bar !== undefined && matchPercent !== null && matchPercent < bar;
  return (
    <div className="flex items-center gap-2">
      <MatchRing percent={matchPercent} />
      {below && <span className="text-[12px] text-ink-muted">Below your {bar}% bar</span>}
    </div>
  );
}

function Screening({ application }: { application: ApplicationSummary }) {
  // **The HR's verdict replaces the engine's** (T19.4). Once a person has
  // decided, that is what the row is about, and the engine's advice beside it
  // read as a second, competing status.
  if (decidedByHr(application)) {
    return <Badge status={application.status} />;
  }
  if (application.decision !== null) {
    return (
      <div className="flex max-w-[320px] flex-col items-start gap-1">
        <Badge status={application.decision} />
        {/* Clamped so a long REVIEW does not stretch the row; the whole
            sentence is on hover and on the candidate's page. */}
        {application.reason !== null && (
          <p title={application.reason} className="line-clamp-2 text-[12px] text-ink-muted">
            {application.reason}
          </p>
        )}
      </div>
    );
  }

  const processing = application.status === 'PROCESSING';
  return (
    <span
      className={cn(
        'flex items-center gap-1.5 text-[13px]',
        application.status === 'FAILED' ? 'text-review' : 'text-ink-muted',
      )}
    >
      {processing && <Loader size={13} strokeWidth={2} className="animate-spin" />}
      <span>{PROGRESS[application.status] ?? application.status}</span>
      {/* The reason the worker gave, which is written for the HR to act on —
          "the PDF has no text in it", not a stack trace. */}
      {application.failureReason !== null && (
        <span className="text-[12px] text-ink-muted">— {application.failureReason}</span>
      )}
    </span>
  );
}
