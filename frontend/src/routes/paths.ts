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
  /** CVs sent from the jobs list that matched no opening (T35.1). */
  unmatched: '/jobs/unmatched',
  createJob: '/jobs/new',
  jobDetail: (jobId: string) => `/jobs/${jobId}`,
  /** One CV sent to an opening. The id alone, because that is what
   * `GET /applications/{id}` takes and the opening comes back with the answer
   * — a second id in the address would be one nothing verifies. */
  application: (applicationId: string) => `/applications/${applicationId}`,
  /** The account, and the two things on it a person may change. Named for what
   * it is: "settings" promised knobs this product does not have, and what the
   * page actually holds is who you are. */
  profile: '/profile',
} as const;
