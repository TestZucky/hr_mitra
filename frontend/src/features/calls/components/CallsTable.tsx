import { ChevronRight, Phone } from 'lucide-react';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { EmptyState } from '@/components/ui/EmptyState';
import { ScorePill } from '@/components/ui/ScorePill';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { formatDate, formatDuration } from '@/lib/format';
import type { CallWithRelations } from '../types';

const HEADERS = ['Candidate', 'Job', 'Status', 'Duration', 'Score', 'Scheduled', ''];

interface CallsTableProps {
  calls: CallWithRelations[];
  selectedCallId: string | null;
  onSelect: (callId: string) => void;
}

export function CallsTable({ calls, selectedCallId, onSelect }: CallsTableProps) {
  return (
    <Table headers={HEADERS}>
      {calls.length === 0 && (
        <TableMessageRow colSpan={HEADERS.length}>
          <EmptyState
            icon={Phone}
            title="No calls yet"
            subtitle="AI calls will appear here once you start phone screens from the Candidate Detail page."
          />
        </TableMessageRow>
      )}
      {calls.map(({ call, candidate, job }) => {
        const candidateName = candidate?.name ?? '—';
        return (
          <TableRow
            key={call.id}
            selected={call.id === selectedCallId}
            onActivate={() => onSelect(call.id)}
          >
            <TableCell className="font-medium">
              <div className="flex items-center gap-2">
                <Avatar name={candidate?.name ?? '?'} />
                {candidateName}
              </div>
            </TableCell>
            <TableCell className="max-w-[180px] text-ink-muted">
              <span className="block truncate">{job?.title ?? '—'}</span>
            </TableCell>
            <TableCell>
              <Badge status={call.status} />
            </TableCell>
            <TableCell className="text-ink-muted tabular-nums">
              {formatDuration(call.durationSeconds)}
            </TableCell>
            <TableCell>
              <ScorePill score={call.score} />
            </TableCell>
            <TableCell className="text-[12px] text-ink-muted">
              {formatDate(call.scheduledAt)}
            </TableCell>
            <TableCell className="text-ink-subtle">
              <ChevronRight size={15} strokeWidth={1.75} className="ml-auto" />
            </TableCell>
          </TableRow>
        );
      })}
    </Table>
  );
}
