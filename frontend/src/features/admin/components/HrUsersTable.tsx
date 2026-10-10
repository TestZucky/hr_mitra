import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { formatDate, formatDateTime } from '@/lib/format';
import type { AdminHrUser } from '@/types';

const HEADERS = [
  'Email',
  'Country',
  'Signed up',
  'Verified',
  'Openings',
  'CVs',
  'Last active',
] as const;

/**
 * Every HR, newest first. Their address and their counts, the one place in
 * the product that lists more than one HR, and it shows nothing of anybody's
 * candidates.
 */
export function HrUsersTable({ hrUsers }: { hrUsers: AdminHrUser[] }) {
  return (
    <Table headers={HEADERS}>
      {hrUsers.length === 0 && (
        <TableMessageRow colSpan={HEADERS.length}>
          <div className="p-10 text-center text-[13.5px] text-ink-muted">
            Nobody has signed up yet.
          </div>
        </TableMessageRow>
      )}
      {hrUsers.map((hr) => (
        <TableRow key={hr.id}>
          <TableCell className="font-medium max-md:pb-1.5">{hr.email}</TableCell>
          <TableCell label="Country">{hr.country}</TableCell>
          <TableCell label="Signed up" className="whitespace-nowrap">
            {formatDate(hr.signedUpAt)}
          </TableCell>
          <TableCell label="Verified" className={hr.verified ? undefined : 'text-ink-muted'}>
            {hr.verified ? 'Yes' : 'Not yet'}
          </TableCell>
          <TableCell label="Openings" className="tabular-nums">
            {hr.openings}
          </TableCell>
          <TableCell label="CVs" className="tabular-nums">
            {hr.cvs}
          </TableCell>
          <TableCell label="Last active" className="whitespace-nowrap">
            {hr.lastActiveAt ? (
              formatDateTime(hr.lastActiveAt)
            ) : (
              <span className="text-ink-muted">-</span>
            )}
          </TableCell>
        </TableRow>
      ))}
    </Table>
  );
}
