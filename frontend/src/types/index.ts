/** What the API calls them. There is no "Paused": a job goes draft → open →
 * closed, forwards only, and nothing in the backend can produce anything else. */
export type JobStatus = 'DRAFT' | 'OPEN' | 'CLOSED';

/** Whether T13 has extracted the requirements from the description yet. */
export type RequirementsStatus = 'PENDING' | 'READY' | 'FAILED';
export type ScreeningStatus = 'PASS' | 'REJECT' | 'REVIEW' | 'Pending';
export type CallStatus = 'Scheduled' | 'Completed' | 'In Progress' | 'Cancelled';

/**
 * An opening, exactly as `GET /jobs` sends it.
 *
 * Named and shaped after the API rather than after what a screen would like,
 * so there is one vocabulary and no translation layer to keep in step. The
 * nullable fields really can be absent: they were added to `jobs` after rows
 * already existed (T08.1a).
 */
export interface Job {
  id: string;
  title: string;
  /** The pasted job description. A file can be attached as well — `jdFileName`. */
  description: string;
  department: string | null;
  location: string | null;
  /** Lakhs per annum, as a decimal string — `"18.00"`. A string because that is
   * what `numeric` serialises to, and parsing it to a float to display it is how
   * money starts drifting. */
  salaryMinLpa: string | null;
  salaryMaxLpa: string | null;
  experience: string | null;
  noticePeriod: string | null;
  /** The uploaded JD's name, or null when none was uploaded (T09.2b). */
  jdFileName: string | null;
  status: JobStatus;
  requirementsStatus: RequirementsStatus;
}

export interface Candidate {
  id: string;
  jobId: string;
  name: string;
  email: string;
  phone: string;
  experienceYears: number;
  currentRole: string;
  currentCompany: string;
  location: string;
  screeningStatus: ScreeningStatus;
  score: number | null;
  noticePeriod: string;
  currentCTC: string;
  expectedCTC: string;
  screeningEvidence: string;
  keyStrengths: string[];
  concerns: string[];
  callId?: string;
}

export interface TranscriptEntry {
  speaker: 'AI' | 'Candidate';
  text: string;
}

export interface Call {
  id: string;
  candidateId: string;
  jobId: string;
  status: CallStatus;
  durationSeconds: number | null;
  score: number | null;
  summary: string;
  transcript: TranscriptEntry[];
  /** ISO date-time. */
  scheduledAt: string;
}

/** The signed-in HR, as `GET /auth/me` returns them. No role: there are none
 * (D10), and one HR owns everything they can see. */
export interface User {
  name: string;
  email: string;
  /** Asked for at signup and editable later, so it can be absent on an older account. */
  companyName: string | null;
  /** Whether the address has been confirmed. An unverified HR can sign in and
   * look around; what they cannot do is create an opening or upload a CV. */
  emailVerified: boolean;
}
