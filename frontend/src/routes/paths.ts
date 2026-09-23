/** Single source of truth for route URLs. */
export const paths = {
  landing: '/',
  login: '/login',
  signup: '/signup',
  /** Where the verification email's link lands; the token is a query parameter. */
  verify: '/verify',
  jobs: '/jobs',
  /** The openings put away. Its own address rather than a filter on the list,
   * because archiving is not a status — a draft, an open and a closed opening
   * can each be archived. */
  archivedJobs: '/jobs/archived',
  createJob: '/jobs/new',
  jobDetail: (jobId: string) => `/jobs/${jobId}`,
  /** One CV sent to an opening. The id alone, because that is what
   * `GET /applications/{id}` takes and the opening comes back with the answer
   * — a second id in the address would be one nothing verifies. */
  application: (applicationId: string) => `/applications/${applicationId}`,
  settings: '/settings',
  /** The HR's own history (T20a.3). Under settings because it is about the
   * account rather than about the hiring work. */
  activity: '/settings/activity',
} as const;
