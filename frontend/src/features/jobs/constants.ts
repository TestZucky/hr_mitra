import type { JobStatus, ScreeningStatus } from '@/types';

export const JOB_STATUS_FILTERS = [
  'All',
  'Active',
  'Paused',
  'Draft',
  'Closed',
] as const satisfies readonly (JobStatus | 'All')[];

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
