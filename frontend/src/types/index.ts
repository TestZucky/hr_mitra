export type JobStatus = 'Active' | 'Paused' | 'Draft' | 'Closed';
export type ScreeningStatus = 'PASS' | 'REJECT' | 'REVIEW' | 'Pending';
export type CallStatus = 'Scheduled' | 'Completed' | 'In Progress' | 'Cancelled';

export interface Job {
  id: string;
  title: string;
  department: string;
  location: string;
  /** Lakhs per annum. */
  salaryMin: number;
  /** Lakhs per annum. */
  salaryMax: number;
  experience: string;
  noticePeriod: string;
  status: JobStatus;
  jd: string;
  /** ISO date (YYYY-MM-DD). */
  createdAt: string;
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
}
