import { RefreshCw, TriangleAlert } from 'lucide-react';
import { useSearchParams } from 'react-router';
import { Button } from '@/components/ui/Button';
import { Card, CardHeader } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Select } from '@/components/ui/FormControls';
import type { TaskState } from '@/types';
import { STATE_LABELS, TASK_LABELS, taskLabel } from '../queueLabels';
import { useQueueNow } from '../useQueueNow';
import { useQueueTasks } from '../useQueueTasks';
import { QueueTasksTable } from './QueueTasksTable';
import { StatTile } from './StatTile';

const STATE_FILTERS = ['All', ...Object.values(STATE_LABELS)] as const;
type StateFilter = (typeof STATE_FILTERS)[number];

/**
 * The queue, for the owner (T42): what is on it now, how each task has done
 * over the last day, and every task with what happened to it. The page
 * somebody opens after the pager goes off — the alerts stay the pager.
 *
 * Read-only on purpose: re-running a screening costs a model call and can
 * race the worker, and an HR can already upload again.
 */
export function QueueTab() {
  const [params, setParams] = useSearchParams();
  const task = params.get('task') ?? '';
  const stateLabel = (STATE_FILTERS.find((option) => option === params.get('state')) ??
    'All') as StateFilter;
  const state = (Object.entries(STATE_LABELS).find(([, label]) => label === stateLabel)?.[0] ??
    undefined) as TaskState | undefined;

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };

  const { queue, error } = useQueueNow();
  const tasks = useQueueTasks(task || undefined, state);

  return (
    <>
      <div className="mb-2 flex items-center justify-between gap-3">
        <h2 className="text-[15px] font-semibold tracking-[-0.2px] text-ink">Now</h2>
        <span className="text-[12px] text-ink-muted" aria-live="polite">
          {error
            ? `Could not refresh: ${error.message}`
            : queue
              ? 'Updates every 5 seconds'
              : 'Loading…'}
        </span>
      </div>
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <StatTile label="Waiting" value={queue?.now.waiting ?? null} detail="Not yet picked up" />
        <StatTile label="Running" value={queue?.now.running ?? null} detail="Held by a worker" />
        <StatTile
          label="Scheduled to retry"
          value={queue?.now.scheduledRetries ?? null}
          detail="Failed, waiting for another attempt"
        />
      </div>

      <Card className="mb-10">
        <CardHeader>Last 24 hours</CardHeader>
        {queue && queue.last24Hours.length === 0 ? (
          <p className="px-5 py-4 text-[13px] text-ink-muted">Nothing has run in the last day.</p>
        ) : (
          <table className="w-full text-[13.5px]">
            <thead>
              <tr className="text-left text-[11px] font-semibold tracking-[0.4px] text-ink-muted uppercase">
                <th scope="col" className="px-5 py-2.5">
                  Task
                </th>
                <th scope="col" className="px-3 py-2.5 text-right">
                  Succeeded
                </th>
                <th scope="col" className="px-3 py-2.5 text-right">
                  Failed
                </th>
                <th scope="col" className="px-5 py-2.5 text-right">
                  Retried
                </th>
              </tr>
            </thead>
            <tbody>
              {queue?.last24Hours.map((row) => (
                <tr key={row.task} className="border-t border-line-soft">
                  <td className="px-5 py-2.5">{taskLabel(row.task)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{row.succeeded}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{row.failed}</td>
                  <td className="px-5 py-2.5 text-right tabular-nums">{row.retried}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 max-sm:w-full">
          <h2 className="mr-2 text-[15px] font-semibold tracking-[-0.2px] text-ink">Tasks</h2>
          <Select
            aria-label="Filter tasks by task"
            className="sm:w-auto"
            value={task}
            onChange={(event) => set('task', event.target.value)}
          >
            <option value="">All tasks</option>
            {Object.entries(TASK_LABELS).map(([name, label]) => (
              <option key={name} value={name}>
                {label}
              </option>
            ))}
          </Select>
          <Button variant="ghost" onClick={tasks.refresh} aria-label="Refresh tasks">
            <RefreshCw size={14} strokeWidth={1.75} aria-hidden /> Refresh
          </Button>
        </div>
        <FilterTabs
          label="Filter tasks by state"
          options={STATE_FILTERS}
          value={stateLabel}
          onChange={(value) => set('state', value === 'All' ? '' : value)}
          size="sm"
        />
      </div>

      {tasks.status === 'loading' && (
        <div className="p-10 text-center text-[14px] text-ink-muted">Loading tasks…</div>
      )}
      {tasks.status === 'error' && tasks.runs.length === 0 && (
        <EmptyState
          icon={TriangleAlert}
          title="Could not load the tasks"
          subtitle={tasks.error?.message ?? ''}
          action={
            <Button variant="ghost" onClick={tasks.refresh}>
              Try again
            </Button>
          }
        />
      )}
      {tasks.status !== 'loading' && (tasks.runs.length > 0 || !tasks.error) && (
        <QueueTasksTable runs={tasks.runs} />
      )}
      {tasks.hasMore && (
        <div className="mt-5 flex justify-center">
          <Button variant="ghost" onClick={tasks.loadMore} disabled={tasks.isLoadingMore}>
            {tasks.isLoadingMore ? 'Loading…' : 'Load more tasks'}
          </Button>
        </div>
      )}
    </>
  );
}
