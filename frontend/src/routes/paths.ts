/** Single source of truth for route URLs. */
export const paths = {
  landing: '/',
  login: '/login',
  signup: '/signup',
  /** Where the verification email's link lands; the token is a query parameter. */
  verify: '/verify',
  jobs: '/jobs',
  createJob: '/jobs/new',
  jobDetail: (jobId: string) => `/jobs/${jobId}`,
  candidateDetail: (jobId: string, candidateId: string) =>
    `/jobs/${jobId}/candidates/${candidateId}`,
  calls: '/calls',
  settings: '/settings',
} as const;
