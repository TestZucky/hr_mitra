import type { TaskState } from '@/types';

/** The worker's tasks, by the names they are sent under, in words (T42). */
export const TASK_LABELS: Record<string, string> = {
  screen_application: 'Screen a CV',
  extract_job_requirements: 'Read requirements',
  'retention.purge': 'Nightly purge',
};

export function taskLabel(task: string): string {
  return TASK_LABELS[task] ?? task;
}

export const STATE_LABELS: Record<TaskState, string> = {
  QUEUED: 'Queued',
  RUNNING: 'Running',
  RETRYING: 'Retrying',
  SUCCEEDED: 'Succeeded',
  FAILED: 'Failed',
};

/** `2250` -> `"2.3 s"`, `90520` -> `"1m 31s"`, null -> `"-"`. */
export function formatMilliseconds(ms: number | null): string {
  if (ms === null) return '-';
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)} s`;
  const seconds = Math.round(ms / 1000);
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}
