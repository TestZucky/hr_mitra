import type { JobStatus, ScreeningStatus } from '@/types';

/**
 * The status tabs, as they are written on screen.
 *
 * Display text rather than the API's values, because `FilterTabs` renders the
 * option it is given. `JOB_STATUS_BY_FILTER` turns the chosen one back into
 * what the API understands, at the one place that asks it something — which is
 * also where "All" correctly becomes no filter at all.
 *
 * **No "Paused".** The API has no such status and nothing can produce one.
 */
export const JOB_STATUS_FILTERS = ['All', 'Draft', 'Open', 'Closed'] as const;

export type JobStatusFilter = (typeof JOB_STATUS_FILTERS)[number];

export const JOB_STATUS_BY_FILTER = {
  All: undefined,
  Draft: 'DRAFT',
  Open: 'OPEN',
  Closed: 'CLOSED',
} as const satisfies Record<JobStatusFilter, JobStatus | undefined>;

export const SCREENING_STATUS_FILTERS = [
  'All',
  'PASS',
  'REVIEW',
  'REJECT',
  'Pending',
] as const satisfies readonly (ScreeningStatus | 'All')[];

export const JOB_LOCATIONS = [
  'Pune',
  'Mumbai',
  'Bengaluru',
  'Hyderabad',
  'Chennai',
  'Delhi',
  'Remote',
] as const;

export const NOTICE_PERIODS = [
  'Immediate',
  '15 days',
  '30 days',
  '45 days',
  '60 days',
  '90 days',
] as const;
