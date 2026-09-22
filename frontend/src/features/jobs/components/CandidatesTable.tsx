import { Loader, Users } from 'lucide-react';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { EmptyState } from '@/components/ui/EmptyState';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { cn } from '@/lib/cn';
import type { ApplicationSummary } from '@/types';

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
 * **Rows do not link anywhere yet.** The detail page is still fixture-driven
 * and T19 rebuilds it on applications; a link from here would land on a screen
 * that redirects back to the jobs list, which reads as a bug rather than as an
 * unbuilt page.
 */

const HEADERS = ['Candidate', 'Email', 'Phone', 'Screening'];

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

export function CandidatesTable({ applications }: { applications: ApplicationSummary[] }) {
  return (
    <Table headers={HEADERS}>
      {applications.length === 0 && (
        <TableMessageRow colSpan={HEADERS.length}>
          <EmptyState
            icon={Users}
            title="No candidates yet"
            subtitle="Upload CVs above to start screening candidates for this role."
          />
        </TableMessageRow>
      )}
      {applications.map((application) => (
        <TableRow key={application.id}>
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
          <TableCell label="Email" className="break-all text-ink-muted">
            {application.candidateEmail ?? <Unknown />}
          </TableCell>
          <TableCell label="Phone" className="text-ink-muted">
            {application.candidatePhoneNumber ?? <Unknown />}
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
