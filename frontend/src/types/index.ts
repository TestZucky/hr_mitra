/** What the API calls them. There is no "Paused": a job goes draft → open →
 * closed, forwards only, and nothing in the backend can produce anything else. */
/** DRAFT until reviewed and published; OPEN is recruiting; HOLD is recruiting
 * paused; CLOSED is finished (T36). Archived is `archivedAt`, not a status. */
export type JobStatus = 'DRAFT' | 'OPEN' | 'HOLD' | 'CLOSED';

/** Whether T13 has extracted the requirements from the description yet.
 * `READY` also means "the HR wrote these themselves", a list somebody checked
 * is the strongest state these can be in (T13.2). */
export type RequirementsStatus = 'PENDING' | 'READY' | 'FAILED';

/** Which of the screening engine's checks decides a requirement (T17.1). */
export type RequirementKind = 'SKILL' | 'EXPERIENCE' | 'LOCATION' | 'CERTIFICATION';

/** A `PREFERRED` item never rejects anybody, it only ever shows up as missing. */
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
  /** What the role is beside what it requires (2026-10-02), null until read. */
  profile: RoleProfile | null;
}

export type Seniority = 'JUNIOR' | 'MID' | 'SENIOR' | 'LEAD';
export type EmploymentType = 'FULL_TIME' | 'PART_TIME' | 'CONTRACT' | 'INTERNSHIP';

/** What the role is: read from the JD with the requirements, corrected with
 * them while the opening is a draft, fixed with them once published. */
export interface RoleProfile {
  responsibilities: string[];
  education: string | null;
  domain: string | null;
  seniority: Seniority | null;
  employmentType: EmploymentType | null;
  experienceMaxYears: number | null;
  languages: string[];
  maxNoticeDays: number | null;
}
/**
 * How far one uploaded CV has got (T10.1).
 *
 * `UPLOADED` the moment the file is stored, `PROCESSING` while the worker has
 * it, then `SCREENED` with a decision or `FAILED` with a reason. After that
 * the candidate's own line (D23): `TELEPHONIC_ROUND` (a PASS goes there by
 * itself, a REVIEW when the HR says), then `SHORTLISTED`, the last step, or
 * `REJECTED`. `NOT_A_CV` is a file that was something else, a job
 * description or an offer letter: skipped, and listed only when asked for.
 */
export type ApplicationStatus =
  | 'UPLOADED'
  | 'PROCESSING'
  | 'SCREENED'
  | 'FAILED'
  | 'TELEPHONIC_ROUND'
  | 'SHORTLISTED'
  | 'REJECTED'
  | 'NOT_A_CV';

/**
 * The HR's own verdict on a candidate (T19.2).
 *
 * Derived from `ApplicationStatus` rather than written out again, because it
 * is a narrower thing than that and not a different one: these are the only
 * statuses a person may set, and the rest are the pipeline's to write.
 */
export type HrVerdict = Extract<ApplicationStatus, 'TELEPHONIC_ROUND' | 'SHORTLISTED' | 'REJECTED'>;

/** What the screening engine concluded. Three and not two: the honest answer to
 * a thin CV is neither yes nor no (T17). */
export type ScreeningDecision = 'PASS' | 'REJECT' | 'REVIEW';

/**
 * One CV sent to an opening, as `GET /jobs/{id}/applications` sends it.
 *
 * Every candidate field is nullable because they are read out of the CV by the
 * worker (T16), null means not parsed yet, or not found in the file. Until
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
  /** Why it is FAILED or NOT_A_CV, written for the HR to read. Null at every
   * other status. */
  failureReason: string | null;
  candidateName: string | null;
  candidateEmail: string | null;
  candidatePhoneNumber: string | null;
  /** The latest screening's verdict, or null when nothing has screened it yet. */
  decision: ScreeningDecision | null;
  /** The sentence behind that verdict, or null with it. */
  reason: string | null;
  /** That screening's match %, 0–100 (D17), or null when there is none or it
   * predates T39. */
  matchPercent: number | null;
}

/**
 * What a candidate list may be narrowed to, on the engine's verdict (T20.1).
 *
 * Four where `ScreeningDecision` has three: **`PENDING` is the absence of a
 * decision**, which is the pile an HR most wants to single out, waiting,
 * being read, or unreadable. It is not something the engine ever concludes, so
 * it is not in that type.
 */
export type ScreeningNarrowing = ScreeningDecision | 'PENDING';

/** Which end of the list to read from. Both are the upload order: sorting by a
 * name or a decision needs a wider cursor, and nothing asks for one yet. */
export type ApplicationSort = 'newest' | 'oldest';

/**
 * How one opening's CVs are doing, as `GET /jobs/{id}/applications/stats` says.
 *
 * **Of the whole opening, not of the page**, and unaffected by the filters,
 * they are what these numbers are chosen from. Counted in the browser until
 * T20.1, which held only while the free allowance was smaller than one page.
 */
export interface ApplicationStats {
  total: number;
  passed: number;
  review: number;
  rejected: number;
  /** Every CV without a decision: waiting, being read, or unreadable. */
  pending: number;
  /** Sent an AI call link: `attended` + `waiting` + `notAttended`. */
  invited: number;
  attended: number;
  /** Holding a link that still works, and no call yet. */
  waiting: number;
  /** The link ran out, or the HR moved them on before a call. */
  notAttended: number;
  /** The latest call's score; `attended` less these is still being scored. */
  callPassed: number;
  callUnsure: number;
  callFailed: number;
  shortlisted: number;
  /** The AI phone screens this opening has used. */
  aiCallsUsed: number;
}

/** Where a candidate's interview is, as the candidates list is narrowed by
 * it: a call scored UNSURE that waits for the HR, a link that ran out before
 * a completed call, or no link ever sent (most often, the free AI phone
 * screens ran out). All only in the telephonic round. */
export type InterviewNarrowing = 'UNSURE' | 'EXPIRED' | 'NO_LINK';

/**
 * What is waiting on the HR across every opening, for the overview. Exact,
 * and each the size of the candidates list under the same filter.
 */
/** `GET /applications/totals`: everything an HR has done here, for their
 * profile (2026-10-03). `passed` counts a candidate who has moved on since. */
export interface Totals {
  openings: number;
  openOpenings: number;
  cvs: number;
  passed: number;
  phoneScreens: number;
  shortlisted: number;
}

/** One of the overview's piles, as the API names it, for marking it done. */
export type AttentionPile =
  | 'TO_REVIEW'
  | 'INTERVIEW_TO_DECIDE'
  | 'EXPIRED_INTERVIEW'
  | 'NO_AI_CALL'
  | 'SHORTLISTED'
  | 'UNREADABLE';

export interface AttentionCounts {
  toReview: number;
  interviewsToDecide: number;
  expiredInterviews: number;
  noAiCall: number;
  shortlisted: number;
  unreadable: number;
}

/**
 * One requirement the engine looked at, and what it found (T17).
 *
 * `evidence` is the quote from the CV that settled it. A matched item **must**
 * have one, without evidence an item is uncertain, never matched, and that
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
  /** Neither met nor missing, the CV did not say enough either way. This is
   * what keeps the engine from rejecting someone on thin evidence (T17). */
  uncertainRequirements: ScreenedRequirement[];
  /** The plain-language explanation the HR actually reads. Always written: a
   * decision somebody cannot understand is not one they can act on. */
  reason: string;
  /** How much of the opening's requirements this run found, 0–100 (D17):
   * arithmetic over the lists above, never an input to the decision. Null for
   * a run with no requirements, and for every run before T39. */
  matchPercent: number | null;
  /** The score part by part (2026-10-02): its total is `matchPercent`. Null
   * for a run with nothing to score and every run before it. */
  scoreBreakdown?: ScoreBreakdown | null;
}

export type ScorePart =
  | 'must_have_skills'
  | 'relevant_experience'
  | 'role_match'
  | 'nice_to_have_skills'
  | 'domain'
  | 'education_certifications'
  | 'achievements_projects';

export interface ScoreBreakdown {
  rubric: string;
  total: number;
  parts: Record<
    ScorePart,
    {
      /** Out of 100, re-spread when the opening does not ask about a part. 0
       * for a part it does not ask about. */
      weight: number;
      points: number;
      items: {
        label: string;
        verdict: 'MATCHED' | 'UNCERTAIN' | 'MISSING';
        evidence: string | null;
      }[];
    }
  >;
  /** What the HR should see beside the score, never in it. */
  flags: string[];
}

/**
 * One run of the engine, with what produced it.
 *
 * `Screening` is what a card renders; this is what the API stores about it. A
 * decision nobody can attribute to a prompt is one nobody can improve on, so
 * the model and the prompt version travel with every run, and the history is
 * a list of these, which is why they need an id and a time of their own.
 */
export interface ScreeningRun extends Screening {
  id: string;
  /** Null when no model answered: the CV had no text, or could not be read. */
  modelName: string | null;
  promptVersion: string | null;
  /** ISO date-time. What orders the history, newest first. */
  createdAt: string;
}

/** What the CV said about the candidate, as `GET /applications/{id}` sends it.
 *
 * Values only, and every one nullable: these are read out of the file by the
 * worker (T16), so null means the CV did not say. The evidence each was taken
 * from is kept on the row but is not here, the place evidence earns its keep
 * on screen is beside a decision, not beside a fact. */
export interface ParsedCandidate {
  currentRole: string | null;
  location: string | null;
  totalExperienceYears: number | null;
  skills: string[];
}

/** Enough of the opening to say what this CV was sent to. The detail endpoint
 * has no job in its path, so without this the page could not name the opening
 * or link back to it without a second request. */
export interface JobBrief {
  id: string;
  title: string;
}

/** A row of the list across openings (T37): a candidate, and the opening they
 * are in, `null` for a CV sent from the jobs list that matched none. */
export interface CandidateSummary extends ApplicationSummary {
  job: JobBrief | null;
}

/**
 * One CV, everything a person needs to decide about it.
 *
 * **The file itself is not here.** A signed URL lasts minutes and a page can
 * sit open far longer, so one minted at page load is a download button that
 * quietly stops working; `GET /applications/{id}/cv` mints one when the HR
 * asks, and records that they did.
 */
export interface ApplicationDetail {
  id: string;
  /** `null` for a CV sent from the jobs list that matched no opening (T35.1). */
  job: JobBrief | null;
  cvFileName: string;
  status: ApplicationStatus;
  failureReason: string | null;
  /** When the HR moved this candidate on against the AI's rejection, if ever
   * (2026-09-29): a CV it rejected, or a call it failed. */
  overriddenAt: string | null;
  /** ISO date-time, and **the token a decision is made against** (T19.2): the
   * same HR may have this candidate open in two tabs, and sending back what
   * they last saw is what lets the second be told rather than silently win. */
  updatedAt: string;
  candidateName: string | null;
  candidateEmail: string | null;
  candidatePhoneNumber: string | null;
  candidate: ParsedCandidate;
  /** The decision that stands, and every one before it, the first of
   * `history` is this same run, so a timeline needs no splicing. */
  screening: ScreeningRun | null;
  history: ScreeningRun[];
  /** Questions for a first call with this candidate, or `null` until the HR
   * has asked for them, written from their CV and the opening, on demand. */
  prescreenQuestions: PrescreenQuestion[] | null;
}

/** The four tabs above the candidate list, as they are written on screen. Not
 * the API's vocabulary: `Pending` is the absence of a decision, which is a
 * label rather than something the engine ever concludes. */
export type ScreeningStatus = 'PASS' | 'REJECT' | 'REVIEW' | 'Pending';

/**
 * An opening, exactly as `GET /jobs` sends it.
 *
 * Named and shaped after the API rather than after what a screen would like,
 * so there is one vocabulary and no translation layer to keep in step. The
 * nullable fields really can be absent: they were added to `jobs` after rows
 * already existed (T08.1a).
 */
/** Where an opening's work is done. What Maya tells a candidate who asks. */
export type WorkMode = 'ONSITE' | 'HYBRID' | 'REMOTE';

/** What an opening's salary amounts are per (2026-10-05). */
export type SalaryPeriod = 'MONTH' | 'YEAR';

export interface Job {
  id: string;
  title: string;
  /** The pasted job description. A file can be attached as well, `jdFileName`. */
  description: string;
  department: string | null;
  location: string | null;
  /** Null only on openings made before it was asked. */
  workMode: WorkMode | null;
  /** Where the opening is, as an ISO 3166 code (2026-10-07): `IN`, `AE`. */
  country: string;
  /** The ISO 4217 code its pay is in, which follows `country`: `INR`, `AED`. */
  currency: string;
  /** The country the JD named when no opening can be in it yet (2026-10-11):
   * the draft's form says we will reach out once it is. */
  unofferedCountry: string | null;
  /** Whole units of `currency` per `salaryPeriod`: 25000 a month, 1800000 a
   * year. All three are null on an opening older than the period. */
  salaryMin: number | null;
  salaryMax: number | null;
  salaryPeriod: SalaryPeriod | null;
  experience: string | null;
  noticePeriod: string | null;
  /** The strictness bar (T39.2): the match % a candidate needs to meet it. A
   * filter only, changing it screens nothing again. */
  minMatchPercent: number;
  /** The most the AI interviewer offers over a candidate's current salary, in
   * percent, or null when she only notes the expectation. */
  maxHikePercent: number | null;
  /** Whether a candidate who reaches the telephonic round is sent an AI phone
   * screen link on their own. Off, the HR calls them or sends one by hand. */
  aiCallsEnabled: boolean;
  /** Whether candidates must be allowed to work in `country` (2026-10-11),
   * and whether the employer sponsors a visa for one who is not. */
  needsWorkRights: boolean;
  sponsorsVisa: boolean;
  /** The uploaded JD's name, or null when none was uploaded (T09.2b). */
  jdFileName: string | null;
  status: JobStatus;
  requirementsStatus: RequirementsStatus;
  /** When the HR checked and saved the form, or null for a draft made from a
   * JD alone whose form still waits for them (JD-first, 2026-10-05). */
  reviewedAt: string | null;
  /**
   * When the HR put this opening away, ISO, or null while it is in their list.
   *
   * **This is what deleting a job means here**: the opening leaves the list and
   * stops taking changes and CVs, and everything sent to it is kept, restoring
   * it brings the lot back. A moment rather than a flag, so the archive can say
   * when each one left.
   */
  archivedAt: string | null;
}

export type QuestionCategory = 'HR' | 'COMMUNICATION' | 'TECHNICAL';

/** One question for a first call, and which part of it it is for. */
export interface PrescreenQuestion {
  category: QuestionCategory;
  text: string;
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
  /** Whether this HR may also read the owner dashboard (D19). Only decides
   * whether the link is shown: `/admin` checks for itself on every request. */
  isOwner: boolean;
  /** Where they are, as an ISO 3166 code, picked from every country at signup. */
  country: string;
  /** Whether the app can be used from `country` yet. False shows the waiting
   * screen; making an opening is refused by the server either way. */
  canUseApp: boolean;
}

/** `GET /admin/overview`: the whole product in numbers, across every HR (T41). */
export interface AdminOverview {
  hrUsers: { total: number; verified: number; newLast7Days: number; newLast30Days: number };
  openings: {
    total: number;
    /** Every status, zero included. */
    byStatus: Record<JobStatus, number>;
    /** On top of a status, so these are counted in `byStatus` too. */
    archived: number;
  };
  cvs: {
    total: number;
    newLast7Days: number;
    newLast30Days: number;
    /** Could not be screened, as things stand now. */
    failed: number;
    /** The last 30 UTC days, oldest first, the empty ones included. */
    perDay: { day: string; count: number }[];
  };
  /** The latest screening of each CV, every decision, zero included. */
  screenings: Record<ScreeningDecision, number>;
  /** Countries not offered yet that HRs signed up from or JDs named
   * (2026-10-11), the most asked for first. */
  waitingCountries: { code: string; name: string; hrUsers: number; jds: number }[];
}

/** One HR in the owner's table: their address and their counts, nothing more. */
export interface AdminHrUser {
  id: string;
  email: string;
  signedUpAt: string;
  verified: boolean;
  /** Where they are, as an ISO 3166 code. */
  country: string;
  openings: number;
  cvs: number;
  /** Their latest audit-log entry; null if they have done nothing recorded. */
  lastActiveAt: string | null;
}

/** Where one queue task is (T42). */
export type TaskState = 'QUEUED' | 'RUNNING' | 'RETRYING' | 'SUCCEEDED' | 'FAILED';

/** `GET /admin/queue/now`: the queue this moment, and each task's last day. */
export interface QueueNow {
  now: {
    /** Not yet handed to a worker; null when Redis cannot say. */
    waiting: number | null;
    /** Handed to a worker and not acknowledged. */
    running: number;
    scheduledRetries: number;
  };
  last24Hours: { task: string; succeeded: number; failed: number; retried: number }[];
}

/** One task in the owner's queue table. Nothing in it is read out of a CV. */
export interface QueueTaskRun {
  id: number;
  task: string;
  /** The application or opening; null for the purge. */
  subjectId: string | null;
  hrEmail: string | null;
  state: TaskState;
  attempt: number;
  queuedAt: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  durationMs: number | null;
  /** The error's type, `TimeoutError`, never its message. */
  errorType: string | null;
  /** For a CV that failed, the reason its HR was shown. */
  failureReason: string | null;
  /** RUNNING for longer than the queue's reclaim window. */
  stuck: boolean;
}

/**
 * The candidate's spoken interview (D21), as the HR sees it on the candidate
 * page, `GET /applications/{id}/interview`.
 */
export type InterviewStatus = 'INVITED' | 'COMPLETED' | 'CANCELLED' | 'EXPIRED';
/** PASS shortlisted them, FAIL rejected them, UNSURE is the HR's. */
export type InterviewResult = 'PASS' | 'UNSURE' | 'FAIL';

export interface InterviewAnswer {
  question: string;
  /** What the candidate said, from our own transcription of their voice. */
  answer: string;
  /** Where the answer sits in the recording, so it can be played alone. */
  startMs: number | null;
  endMs: number | null;
  answered: boolean;
  /** Out of ten. */
  score: number;
  reason: string;
  /** The candidate's own words the reason rests on, when there are any. */
  quote: string | null;
  /** Out of 100 (2026-10-02): the question's points, and what the answer
   * earned of them, to a tenth (4.5 of 15) since 2026-10-05. Null on a link
   * scored on the average. */
  weight?: number | null;
  points?: number | null;
}

/** One of the free plan's limits (D10): used, of how many. */
export interface Allowance {
  used: number;
  allowance: number;
}

/** Past `cvs` a batch is refused, past `jobs` a new opening is, and past
 * `aiPhoneScreens` a candidate still reaches the telephonic round, with no
 * call (D21). */
export interface FreePlan {
  cvs: Allowance;
  jobs: Allowance;
  aiPhoneScreens: Allowance;
}

export interface Interview {
  id: string;
  status: InterviewStatus;
  /** Whether the HR's own step out of the telephonic round waits on this:
   * a live link nobody has completed, or a call not scored yet. */
  awaitingResult: boolean;
  createdAt: string;
  /** Null when the email did not go; the page offers a resend. */
  emailSentAt: string | null;
  expiresAt: string;
  attempts: number;
  completedAt: string | null;
  hasRecording: boolean;
  /** Camera photos from the calls (2026-09-29); 0 when the camera was off. */
  photoCount: number;
  /** How often the candidate asked about other things (2026-10-01), and
   * whether the call was ended for it. */
  offTopicCount: number;
  endedOffTopic: boolean;
  questions: string[];
  /** Null until scored. */
  answers: InterviewAnswer[] | null;
  summary: string | null;
  /** The summary in two parts (2026-10-03): the app's own notes (off topic,
   * salary, notice, the score against the bar), and the model's account.
   * Null `notes` on calls scored before; their `narrative` is the summary. */
  notes: string[] | null;
  narrative: string | null;
  /** The model's good signs and things to check before the next round
   * (2026-10-03), each a short phrase. Null on calls scored before. */
  highlights: string[] | null;
  followUps: string[] | null;
  result: InterviewResult | null;
  /** The call's score out of 100, the one the result was decided on. Null
   * until scored, and on calls scored before it was saved. */
  score: number | null;
}

/** What the link's page may show, `GET /interviews/{token}`. */
export interface PublicInterview {
  /** INVITED is a link that works; the others say why it does not.
   * ROLE_FILLED: the opening was closed. PAUSED: it is paused or archived,
   * and the link works again once it is back. NO_LONGER_NEEDED: the HR
   * decided about the candidate before the call. */
  state: InterviewStatus | 'ROLE_FILLED' | 'PAUSED' | 'NO_LONGER_NEEDED';
  firstName: string | null;
  jobTitle: string;
  company: string | null;
  questionCount: number;
  maxSeconds: number;
}

/** One attempt's session. No script (2026-10-01): the interviewer gets each
 * line from the server, so the questions never reach the browser ahead of time. */
export interface StartedInterview {
  /** Which attempt this is: a page that starts again is a new call. */
  attempt: number;
  questionCount: number;
  maxSeconds: number;
}
