import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { cn } from '@/lib/cn';
import { formatDateTime } from '@/lib/format';
import type { QueueTaskRun, TaskState } from '@/types';
import { STATE_LABELS, formatMilliseconds, taskLabel } from '../queueLabels';

const HEADERS = ['Task', 'About', 'State', 'Attempt', 'When', 'Took', 'Failure'];

/** The dot beside a state. The word is always there too, so it is never colour alone. */
const DOTS: Record<TaskState, string> = {
  QUEUED: 'bg-ink-subtle',
  RUNNING: 'bg-primary',
  RETRYING: 'bg-review',
  SUCCEEDED: 'bg-pass',
  FAILED: 'bg-reject',
};

/**
 * Every task, newest first. The ids and the owner's address say what a task
 * was about; the error is its type and, for a CV, the sentence its HR was
 * shown — nothing read out of the CV itself.
 */
export function QueueTasksTable({ runs }: { runs: QueueTaskRun[] }) {
  return (
    <Table headers={HEADERS}>
      {runs.length === 0 && (
        <TableMessageRow colSpan={HEADERS.length}>
          <div className="p-10 text-center text-[13.5px] text-ink-muted">No tasks match.</div>
        </TableMessageRow>
      )}
      {runs.map((run) => (
        <TableRow key={run.id}>
          <TableCell className="font-medium whitespace-nowrap max-md:pb-1.5">
            {taskLabel(run.task)}
          </TableCell>
          <TableCell label="About" className="max-md:text-right">
            <div>{run.hrEmail ?? <span className="text-ink-muted">The system</span>}</div>
            {run.subjectId && (
              <div className="font-mono text-[11.5px] text-ink-muted" title={run.subjectId}>
                {run.subjectId.slice(0, 8)}…
              </div>
            )}
          </TableCell>
          <TableCell label="State" className="whitespace-nowrap">
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden className={cn('size-1.5 rounded-full', DOTS[run.state])} />
              {STATE_LABELS[run.state]}
              {run.stuck && (
                <span className="ml-1 rounded-sm border border-reject-line bg-reject-tint px-1.5 py-px text-[11px] font-semibold text-reject">
                  Stuck
                </span>
              )}
            </span>
          </TableCell>
          <TableCell label="Attempt" className="tabular-nums">
            {run.attempt}
          </TableCell>
          {/* One column for both times, so the table fits a tablet: when it last
              started, and when it was queued beneath it. */}
          <TableCell label="When" className="whitespace-nowrap max-md:text-right">
            <div>{run.startedAt ? `Started ${formatDateTime(run.startedAt)}` : 'Not started'}</div>
            {run.queuedAt && (
              <div className="text-[12px] text-ink-muted">
                Queued {formatDateTime(run.queuedAt)}
              </div>
            )}
          </TableCell>
          <TableCell label="Took" className="whitespace-nowrap tabular-nums">
            {run.durationMs === null ? <Dash /> : formatMilliseconds(run.durationMs)}
          </TableCell>
          <TableCell
            label="Failure"
            className="max-md:text-right md:max-w-[320px] md:min-w-[220px]"
          >
            {run.errorType ? (
              <>
                <div className="font-mono text-[12px]">{run.errorType}</div>
                {run.failureReason && (
                  <div className="text-[12px] leading-[1.5] text-ink-muted">
                    {run.failureReason}
                  </div>
                )}
              </>
            ) : (
              <Dash />
            )}
          </TableCell>
        </TableRow>
      ))}
    </Table>
  );
}

function Dash() {
  return <span className="text-ink-muted">—</span>;
}
