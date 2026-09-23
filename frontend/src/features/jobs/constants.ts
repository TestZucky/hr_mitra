import type {
  ApplicationSort,
  ApplicationStatus,
  JobStatus,
  ScreeningNarrowing,
  ScreeningStatus,
} from '@/types';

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

/**
 * The decision tabs above the candidate list, as they are written on screen.
 *
 * Display text, because `FilterTabs` renders what it is given.
 * `NARROWING_BY_FILTER` turns the chosen one into what the API understands, at
 * the one place that asks it something — which is also where "All" correctly
 * becomes no filter at all.
 */
export const SCREENING_STATUS_FILTERS = [
  'All',
  'PASS',
  'REVIEW',
  'REJECT',
  'Pending',
] as const satisfies readonly (ScreeningStatus | 'All')[];

export type ScreeningFilter = (typeof SCREENING_STATUS_FILTERS)[number];

export const NARROWING_BY_FILTER = {
  All: undefined,
  PASS: 'PASS',
  REVIEW: 'REVIEW',
  REJECT: 'REJECT',
  // Not a decision the engine reaches — the absence of one (T20.1).
  Pending: 'PENDING',
} as const satisfies Record<ScreeningFilter, ScreeningNarrowing | undefined>;

/**
 * Where a CV has got to, which is a different question from what the engine
 * decided: the last two are the HR's own verdict (T10.1). Written the way they
 * are read, and mapped to the API's values at the one place that asks.
 */
export const APPLICATION_STATUS_FILTERS = {
  '': 'Any status',
  UPLOADED: 'Waiting to be screened',
  PROCESSING: 'Being screened',
  SCREENED: 'Screened',
  FAILED: 'Could not be read',
  SHORTLISTED: 'Shortlisted',
  REJECTED: 'Rejected',
} as const satisfies Record<ApplicationStatus | '', string>;

/** Both are the upload order. Sorting by a name needs a wider cursor than the
 * API issues, and nothing has asked for one (T20.1). */
export const APPLICATION_SORTS = {
  newest: 'Newest first',
  oldest: 'Oldest first',
} as const satisfies Record<ApplicationSort, string>;

/**
 * The job titles a dropdown can save somebody typing.
 *
 * **Suggestions, not a list to choose from** — see `ComboBox`. Most openings
 * are one of these and some are "Staff SRE, Platform (Contract)", so a closed
 * list would be wrong exactly where it matters and a bare text field makes
 * everybody type the common case.
 */
export const COMMON_JOB_TITLES = [
  'Software Engineer',
  'Senior Software Engineer',
  'Backend Engineer',
  'Frontend Engineer',
  'Full Stack Engineer',
  'Engineering Manager',
  'QA Engineer',
  'DevOps Engineer',
  'Data Engineer',
  'Data Analyst',
  'Data Scientist',
  'Product Manager',
  'Product Designer',
  'UI/UX Designer',
  'Business Analyst',
  'Project Manager',
  'Sales Executive',
  'Account Manager',
  'Customer Success Manager',
  'Marketing Manager',
  'Content Writer',
  'HR Executive',
  'Talent Acquisition Specialist',
  'Finance Analyst',
  'Operations Manager',
] as const;

/** The same idea for departments, which repeat far more than titles do. */
export const COMMON_DEPARTMENTS = [
  'Engineering',
  'Product',
  'Design',
  'Data',
  'Quality Assurance',
  'IT & Infrastructure',
  'Sales',
  'Marketing',
  'Customer Success',
  'Human Resources',
  'Finance',
  'Legal',
  'Operations',
] as const;

/**
 * Experience, as bands rather than as free text.
 *
 * The column is a string and stays one — "4-7 years" is what an HR writes and
 * what T13 reads. What changed is how it is *entered*: a text field took
 * "-5 years" and "abcd" and sent both, and every real answer is one of these.
 * The empty string is the first option because the field is optional.
 */
export const EXPERIENCE_BANDS = [
  '',
  'Fresher',
  '0-1 years',
  '1-3 years',
  '3-5 years',
  '5-8 years',
  '8-12 years',
  '12+ years',
] as const;

export const JOB_LOCATIONS = [
  'Pune',
  'Mumbai',
  'Bengaluru',
  'Hyderabad',
  'Chennai',
  'Delhi',
  'Remote',
] as const;

/**
 * What the pay band may hold, mirroring `jobs/resource.py`.
 *
 * Copied, not fetched, for the same reason as the CV limits below: the server
 * enforces it whatever the browser believes, and this exists so a typo is
 * refused as it is typed rather than after a round trip. `numeric(5, 2)` is
 * where 999.99 comes from.
 */
export const MAX_SALARY_LPA = 999.99;

/** A working life, not a career, mirroring `MAX_YEARS` in `jobs/resource.py`.
 * Anything past it is a typo the form can refuse as it is typed. */
export const MAX_REQUIREMENT_YEARS = 60;

/** Lakhs per annum, to two places — which is what the column holds. */
export const SALARY_DECIMALS = 2;

export const NOTICE_PERIODS = [
  'Immediate',
  '15 days',
  '30 days',
  '45 days',
  '60 days',
  '90 days',
] as const;

/**
 * What one bulk CV upload may carry, mirroring `applications/service.py` and
 * `core/request_limits.py`.
 *
 * **Copied, not fetched.** They are the server's rules and it enforces them
 * whatever the browser believes — these exist so that an HR who picked a
 * hundred and one files is told before a fifty-megabyte upload rather than
 * after it. The cost is two places to change, which is why each one says where
 * its twin lives.
 */
export const MAX_CV_FILES = 100;

/** Per file. The server names the file in its refusal; so does the card. */
export const MAX_CV_BYTES = 5 * 1024 * 1024;

/** The whole request, which the server refuses unread from `Content-Length`. */
export const MAX_CV_BATCH_BYTES = 50 * 1024 * 1024;
