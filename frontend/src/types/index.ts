/** What the API calls them. There is no "Paused": a job goes draft → open →
 * closed, forwards only, and nothing in the backend can produce anything else. */
export type JobStatus = 'DRAFT' | 'OPEN' | 'CLOSED';

/** Whether T13 has extracted the requirements from the description yet.
 * `READY` also means "the HR wrote these themselves" — a list somebody checked
 * is the strongest state these can be in (T13.2). */
export type RequirementsStatus = 'PENDING' | 'READY' | 'FAILED';

/** Which of the screening engine's checks decides a requirement (T17.1). */
export type RequirementKind = 'SKILL' | 'EXPERIENCE' | 'LOCATION' | 'CERTIFICATION';

/** A `PREFERRED` item never rejects anybody — it only ever shows up as missing. */
export type Necessity = 'REQUIRED' | 'PREFERRED';

/** One thing an opening asks for, as `GET /jobs/{id}/requirements` sends it. */
export interface Requirement {
  kind: RequirementKind;
  /** What the HR reads: `Python`, `Pune`, `FastAPI, Flask or Django`. */
  label: string;
  necessity: Necessity;
  /** Any one of these satisfies it. Empty for an ordinary requirement. */
  alternatives: string[];
  /** Years asked for. Null for every kind but `EXPERIENCE`. */
  minimumYears: number | null;
}

/**
 * What an opening asks of a candidate, and whether anybody has read it yet.
 *
 * The two travel together because neither is much use alone: an empty list
 * under `READY` is an opening that asks for nothing in particular, under
 * `PENDING` one nobody has read yet, and under `FAILED` one nobody could.
 */
export interface JobRequirements {
  status: RequirementsStatus;
  requirements: Requirement[];
}
/**
 * How far one uploaded CV has got (T10.1).
 *
 * `UPLOADED` the moment the file is stored, `PROCESSING` while the worker has
 * it, then `SCREENED` with a decision or `FAILED` with a reason.
 * `SHORTLISTED` and `REJECTED` are the HR's own verdict afterwards, which is a
 * different thing from what the engine decided.
 */
export type ApplicationStatus =
  'UPLOADED' | 'PROCESSING' | 'SCREENED' | 'FAILED' | 'SHORTLISTED' | 'REJECTED';

/** What the screening engine concluded. Three and not two: the honest answer to
 * a thin CV is neither yes nor no (T17). */
export type ScreeningDecision = 'PASS' | 'REJECT' | 'REVIEW';

/**
 * One CV sent to an opening, as `GET /jobs/{id}/applications` sends it.
 *
 * Every candidate field is nullable because they are read out of the CV by the
 * worker (T16) — null means not parsed yet, or not found in the file. Until
 * then `cvFileName` is the only thing that names a row, which is why it is
 * always there.
 *
 * The CV's text and parsed data are deliberately **not** here: this is the list
 * a screen polls, and the detail page (T19) is where those belong.
 */
export interface ApplicationSummary {
  id: string;
  /** What the HR called the file. The handle on a row before anything is parsed. */
  cvFileName: string;
  status: ApplicationStatus;
  /** Why it is FAILED, written for the HR to read. Null at every other status. */
  failureReason: string | null;
  candidateName: string | null;
  candidateEmail: string | null;
  candidatePhoneNumber: string | null;
  /** The latest screening's verdict, or null when nothing has screened it yet. */
  decision: ScreeningDecision | null;
}

/**
 * One requirement the engine looked at, and what it found (T17).
 *
 * `evidence` is the quote from the CV that settled it. A matched item **must**
 * have one — without evidence an item is uncertain, never matched — and that
 * rule is the whole reason the field is here rather than a bare list of
 * labels: a screen that shows "✓ Python" with nothing behind it is asking the
 * HR to take the model's word for it.
 */
export interface ScreenedRequirement {
  /** The requirement as the opening asks for it: `Python`, `4 years`, `Pune`. */
  label: string;
  /** The words from the CV behind this. `null` for something that is simply
   * not there, which is what a missing item is. */
  evidence: string | null;
}

/**
 * One run of the screening engine over one CV, as `cv_screenings` stores it.
 *
 * **No headline score.** The TDD is explicit that "87%" is not useful: what an
 * HR can act on is which requirements were met, which were not, which could
 * not be settled, and a sentence saying why. A number is a summary of a
 * judgement nobody can check.
 */
export interface Screening {
  decision: ScreeningDecision;
  matchedRequirements: ScreenedRequirement[];
  missingRequirements: ScreenedRequirement[];
  /** Neither met nor missing — the CV did not say enough either way. This is
   * what keeps the engine from rejecting someone on thin evidence (T17). */
  uncertainRequirements: ScreenedRequirement[];
  /** The plain-language explanation the HR actually reads. Always written: a
   * decision somebody cannot understand is not one they can act on. */
  reason: string;
}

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
  /** The HR's own verdict, which is not the engine's — they can disagree, and
   * the whole point of REVIEW is that the person decides. */
  screeningStatus: ScreeningStatus;
  noticePeriod: string;
  currentCTC: string;
  expectedCTC: string;
  /** What the engine decided and why. `null` until a CV has been screened. */
  screening: Screening | null;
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
