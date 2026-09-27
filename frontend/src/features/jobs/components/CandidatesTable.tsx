import { Loader, SearchX, Users } from 'lucide-react';
import { useNavigate } from 'react-router';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { EmptyState } from '@/components/ui/EmptyState';
import { MatchRing } from '@/components/ui/MatchRing';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import type { ApplicationSummary, CandidateSummary, HrVerdict } from '@/types';

/**
 * The CVs sent to an opening, as the API has them.
 *
 * **Every column is something the API actually sends.** The design came with
 * experience, location, notice period and a score; none of those is on
 * `GET /jobs/{id}/applications`, and two of them are not anywhere yet,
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
 * **The verdict is the % against the opening's bar** (D23), and carries its
 * reason: which side of the bar, and what the CV left open. A REJECT shows no
 * % at all, it may be a hard rule that failed at 62%, and a ring there would
 * only invite the question the reason already answers.
 */

// "Match" beside "Screening": the % (T39.3, D17) reads as a detail of the
// decision, not as a ranking of its own.
const HEADERS = ['Candidate', 'Email', 'Phone', 'Match', 'Screening'];
// With the opening each row is in, for the list across openings (T37).
const HEADERS_WITH_OPENING = ['Candidate', 'Opening', 'Email', 'Phone', 'Match', 'Screening'];

/** What a row says when nothing has decided anything about it yet. The status
 * is the API's, the words are the HR's. */
const PROGRESS: Record<string, string> = {
  UPLOADED: 'Waiting for AI analysis',
  PROCESSING: 'AI analysis in progress…',
  SCREENED: 'AI analysis done',
  FAILED: 'Could not be read',
};

type CandidatesTableProps = {
  /** Whether the list has been narrowed. An empty list means two different
   * things, nothing sent yet, or nothing matching, and only one of them is
   * solved by uploading a CV. */
  isFiltered?: boolean;
} & (
  | { applications: ApplicationSummary[]; withOpening?: false }
  /** Rows from across openings, with a column saying which one each is in. */
  | { applications: CandidateSummary[]; withOpening: true }
);

export function CandidatesTable(props: CandidatesTableProps) {
  const { applications, isFiltered = false } = props;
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
              {/* Room on the right for the match, pinned there on a phone. */}
              <div className="min-w-0 max-md:pr-12">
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
          {/* Email and phone are on the candidate's page. A phone's row is for
              deciding who to open, and two lines of contact details per
              candidate halved how many fit on the screen. */}
          <TableCell label="Email" className="break-all text-ink-muted max-md:hidden!">
            {application.candidateEmail ?? <Unknown />}
          </TableCell>
          <TableCell label="Phone" className="text-ink-muted max-md:hidden!">
            {application.candidatePhoneNumber ?? <Unknown />}
          </TableCell>
          {/* On a phone, pinned beside the name instead of on a row of its
              own, so a candidate is three lines, not six. */}
          <TableCell className="max-md:absolute max-md:top-4 max-md:right-5">
            <Match application={application} />
          </TableCell>
          {/* No caption when stacked: under the name, indented to it, the
              badge and its reason say what they are. */}
          <TableCell className="max-md:pt-2 max-md:pl-10">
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
  return <span className="text-ink-subtle">-</span>;
}

/** Whether the candidate has moved on from the AI analysis (D23), by
 * passing, or by a person, which is what the row shows once they have. */
function movedOn(
  application: ApplicationSummary,
): application is ApplicationSummary & { status: HrVerdict } {
  return (
    application.status === 'TELEPHONIC_ROUND' ||
    application.status === 'SHORTLISTED' ||
    application.status === 'REJECTED'
  );
}

function Match({ application }: { application: ApplicationSummary }) {
  if (application.decision === 'REJECT' && !movedOn(application)) return <Unknown />;
  return <MatchRing percent={application.matchPercent} />;
}

function Screening({ application }: { application: ApplicationSummary }) {
  // **Where the candidate has got to replaces the engine's verdict** (T19.4,
  // D23). Once they have moved on that is what the row is about, and the
  // verdict beside it read as a second, competing status; the reason under it
  // still says why the AI analysis came out as it did.
  if (application.decision !== null || movedOn(application)) {
    return (
      <div className="flex max-w-[320px] flex-col items-start gap-1">
        <Badge
          status={movedOn(application) ? application.status : (application.decision ?? 'Pending')}
        />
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
      {/* The reason the worker gave, which is written for the HR to act on,
          "the PDF has no text in it", not a stack trace. */}
      {application.failureReason !== null && (
        <span className="text-[12px] text-ink-muted">({application.failureReason})</span>
      )}
    </span>
  );
}
