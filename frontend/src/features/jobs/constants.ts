import type {
  ApplicationSort,
  ApplicationStatus,
  SalaryPeriod,
  ScreeningNarrowing,
  ScreeningStatus,
  WorkMode,
} from '@/types';

/**
 * The decision tabs above the candidate list, as they are written on screen.
 *
 * Display text, because `FilterTabs` renders what it is given.
 * `NARROWING_BY_FILTER` turns the chosen one into what the API understands, at
 * the one place that asks it something, which is also where "All" correctly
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
  // Not a decision the engine reaches, the absence of one (T20.1).
  Pending: 'PENDING',
} as const satisfies Record<ScreeningFilter, ScreeningNarrowing | undefined>;

/**
 * Where a CV has got to, which is a different question from what the engine
 * decided: the last two are the HR's own verdict (T10.1). Written the way they
 * are read, and mapped to the API's values at the one place that asks.
 */
export const APPLICATION_STATUS_FILTERS = {
  '': 'All stages',
  UPLOADED: 'Waiting for AI analysis',
  PROCESSING: 'AI analysis in progress',
  SCREENED: 'AI analysis done',
  FAILED: 'Could not be read',
  TELEPHONIC_ROUND: 'Telephonic round',
  SHORTLISTED: 'Shortlisted',
  REJECTED: 'Rejected',
  // NOT_A_CV is not a stage: those files are named in a note above the list.
} as const satisfies Record<Exclude<ApplicationStatus, 'NOT_A_CV'> | '', string>;

/** Both are the upload order. Sorting by a name needs a wider cursor than the
 * API issues, and nothing has asked for one (T20.1). */
export const APPLICATION_SORTS = {
  newest: 'Newest first',
  oldest: 'Oldest first',
} as const satisfies Record<ApplicationSort, string>;

/**
 * The job titles a dropdown can save somebody typing, across industries.
 *
 * **Suggestions, not a list to choose from**: see `ComboBox`. Most openings
 * are one of these and some are "Staff SRE, Platform (Contract)", so a closed
 * list would be wrong exactly where it matters and a bare text field makes
 * everybody type the common case. Not only software: the product screens for
 * any role, so the list covers the industries it is used in.
 */
export const COMMON_JOB_TITLES = [
  // Technology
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
  'IT Support Engineer',
  'Network Engineer',
  'Product Manager',
  'Product Designer',
  'UI/UX Designer',
  // Business and management
  'Business Analyst',
  'Project Manager',
  'Operations Manager',
  'Operations Executive',
  'Administrative Assistant',
  'Office Manager',
  // Sales, marketing and service
  'Sales Executive',
  'Sales Manager',
  'Business Development Executive',
  'Area Sales Manager',
  'Territory Sales Manager',
  'Relationship Manager',
  'Account Manager',
  'Customer Success Manager',
  'Customer Support Executive',
  'Telecaller',
  'Marketing Manager',
  'Digital Marketing Executive',
  'Content Writer',
  'Graphic Designer',
  // People and finance
  'HR Executive',
  'HR Manager',
  'Talent Acquisition Specialist',
  'Accountant',
  'Finance Analyst',
  'Chartered Accountant',
  'Auditor',
  'Company Secretary',
  'Legal Associate',
  // Banking and insurance
  'Branch Manager',
  'Loan Officer',
  'Credit Analyst',
  'Insurance Advisor',
  // Manufacturing and engineering
  'Production Engineer',
  'Quality Control Inspector',
  'Maintenance Engineer',
  'Mechanical Engineer',
  'Electrical Engineer',
  'Civil Engineer',
  'Site Engineer',
  'Plant Manager',
  'Machine Operator',
  'Technician',
  // Supply chain and logistics
  'Supply Chain Manager',
  'Procurement Executive',
  'Warehouse Supervisor',
  'Logistics Coordinator',
  'Delivery Executive',
  'Driver',
  // Healthcare and pharma
  'Staff Nurse',
  'Doctor',
  'Pharmacist',
  'Lab Technician',
  'Medical Representative',
  'Clinical Research Associate',
  // Education
  'Teacher',
  'Lecturer',
  'Academic Counsellor',
  // Retail and hospitality
  'Store Manager',
  'Retail Sales Associate',
  'Cashier',
  'Front Office Executive',
  'Chef',
  'Housekeeping Supervisor',
  'Restaurant Manager',
  // Facilities
  'Security Guard',
  'Electrician',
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
  'Business Development',
  'Marketing',
  'Customer Success',
  'Customer Support',
  'Human Resources',
  'Finance',
  'Accounts',
  'Legal',
  'Administration',
  'Operations',
  'Production',
  'Manufacturing',
  'Quality Control',
  'Maintenance',
  'Research & Development',
  'Supply Chain',
  'Procurement',
  'Logistics',
  'Warehouse',
  'Retail',
  'Hospitality',
  'Clinical',
  'Nursing',
  'Pharmacy',
  'Teaching',
  'Facilities',
  'Security',
] as const;

/**
 * Experience, as a minimum and a maximum in whole years.
 *
 * The column is a string and stays one: "2-4 years" is what an HR writes and
 * what the opening shows. What the form asks for is two numbers, because fixed
 * bands ("1-3", "3-5") had no room for an opening that wants 2 to 4.
 */
export function experienceText(min: string, max: string): string | undefined {
  const years = (count: number) => `${count} ${count === 1 ? 'year' : 'years'}`;
  const low = min === '' ? 0 : Number(min);
  const high = max === '' ? null : Number(max);
  if (high === null) return low === 0 ? undefined : `${low}+ years`;
  if (high === 0) return 'Fresher';
  if (low === 0) return `Up to ${years(high)}`;
  if (low === high) return years(low);
  return `${low}-${high} years`;
}

/**
 * What the pay band may hold, mirroring `MAX_YEARLY_AMOUNT` in `core/pay.py`:
 * 99,999,000 a year in the opening's currency, ₹9.99 crore, typed as 999.99
 * LPA, as a twelfth of it a month, or whole in any other currency.
 *
 * Copied, not fetched, for the same reason as the CV limits below: the server
 * enforces it whatever the browser believes, and this exists so a typo is
 * refused as it is typed rather than after a round trip.
 */
export const MAX_SALARY_LPA = 999.99;
export const MAX_SALARY_A_MONTH = 8_333_250;
export const MAX_SALARY_A_YEAR = 99_999_000;

/** A working life, not a career, mirroring `MAX_YEARS` in `jobs/resource.py`.
 * Anything past it is a typo the form can refuse as it is typed. */
export const MAX_REQUIREMENT_YEARS = 60;

/** The hike cap's bound, mirroring `MAX_HIKE_PERCENT` in `jobs/model.py`. */
export const MAX_HIKE_PERCENT = 200;

/** A yearly band is typed in lakhs, to two places: 18.5 is ₹18,50,000. */
export const SALARY_DECIMALS = 2;

/** How the pay picker names each period: in rupees a month and lakhs a year,
 * the way each is written in an Indian job post, and in any other currency
 * its code: "AED a month", "AED a year". */
export function salaryPeriodLabels(currency: string): Record<SalaryPeriod, string> {
  if (currency === 'INR') return { MONTH: '₹ a month', YEAR: 'LPA (a year)' };
  return { MONTH: `${currency} a month`, YEAR: `${currency} a year` };
}

export const NOTICE_PERIODS = [
  'Immediate',
  '15 days',
  '30 days',
  '45 days',
  '60 days',
  '90 days',
] as const;

/** How each work mode reads, on the form and on the opening. */
export const WORK_MODE_LABELS: Record<WorkMode, string> = {
  ONSITE: 'On-site',
  HYBRID: 'Hybrid',
  REMOTE: 'Remote',
};

/**
 * What one bulk CV upload may carry, mirroring `applications/service.py` and
 * `core/request_limits.py`.
 *
 * **Copied, not fetched.** They are the server's rules and it enforces them
 * whatever the browser believes, these exist so that an HR who picked a
 * hundred and one files is told before a fifty-megabyte upload rather than
 * after it. The cost is two places to change, which is why each one says where
 * its twin lives.
 */
export const MAX_CV_FILES = 100;

/** Per file. The server names the file in its refusal; so does the card. */
export const MAX_CV_BYTES = 5 * 1024 * 1024;

/** The whole request, which the server refuses unread from `Content-Length`. */
export const MAX_CV_BATCH_BYTES = 50 * 1024 * 1024;
