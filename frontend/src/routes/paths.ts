/** Single source of truth for route URLs. */
export const paths = {
  landing: '/',
  login: '/login',
  signup: '/signup',
  /** "Forgot password?": a code by email, then a new password. Public. */
  forgotPassword: '/forgot-password',
  /** The pages every product owes its users. Public. */
  privacy: '/privacy',
  terms: '/terms',
  /** That purchases are not refunded (2026-10-02); the full policy comes
   * back here when the payment gateway is added. */
  refunds: '/refunds',
  contact: '/contact',
  /** What HR Mitra is and why it exists. Public. */
  about: '/about',
  /** One page per thing the product does, written for search
   * (`features/marketing/useCases.ts`). Public. */
  aiResumeScreening: '/ai-resume-screening',
  aiPhoneScreening: '/ai-phone-screening',
  bulkResumeScreening: '/bulk-resume-screening',
  itHiring: '/ai-screening-for-it-hiring',
  recruitmentAgencies: '/ai-screening-for-recruitment-agencies',
  /** The guides' index; each guide is `/guides/<slug>`
   * (`features/guides/guides.ts`). Public. */
  guides: '/guides',
  /** Home once signed in: what needs the HR, and how each opening is doing. */
  overview: '/overview',
  jobs: '/jobs',
  /** The openings put away. Its own address rather than a filter on the list,
   * because archiving is not a status, a draft, an open and a closed opening
   * can each be archived. */
  archivedJobs: '/jobs/archived',
  createJob: '/jobs/new',
  /** Every candidate across every opening (T37). */
  candidates: '/candidates',
  jobDetail: (jobId: string) => `/jobs/${jobId}`,
  /** A draft made from a JD alone, its form to check before it is an
   * opening (JD-first, 2026-10-05). */
  jobSetup: (jobId: string) => `/jobs/${jobId}/setup`,
  /** One CV sent to an opening. The id alone, because that is what
   * `GET /applications/{id}` takes and the opening comes back with the answer,
   * a second id in the address would be one nothing verifies. */
  /** The page a candidate's interview link opens (D21). Public. */
  interview: (token: string) => `/interview/${token}`,
  application: (applicationId: string) => `/applications/${applicationId}`,
  /** The account, and the two things on it a person may change. Named for what
   * it is: "settings" promised knobs this product does not have, and what the
   * page actually holds is who you are. */
  profile: '/profile',
  /** The owner's view of the whole product (T41). Only an owner is shown it,
   * and the API answers anybody else as if it did not exist. */
  admin: '/admin',
} as const;
