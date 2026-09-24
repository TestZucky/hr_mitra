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
            <MatchRing percent={application.matchPercent} />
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

function Screening({ application }: { application: ApplicationSummary }) {
  // **The HR's verdict wins over the engine's** (T19.4). Once a person has
  // decided, that is what the row is about — but the engine's answer stays
  // beside it in small type, because "shortlisted despite a REJECT" is exactly
  // the row somebody scanning this list wants to notice.
  if (application.status === 'SHORTLISTED' || application.status === 'REJECTED') {
    return (
      <span className="flex flex-wrap items-center gap-1.5">
        <Badge status={application.status} />
        {application.decision !== null && (
          <span className="text-[12px] text-ink-muted">screened {application.decision}</span>
        )}
      </span>
    );
  }
  if (application.decision !== null) return <Badge status={application.decision} />;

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
