import { request } from '@/lib/api';
import type {
  ApplicationSort,
  ApplicationStats,
  ApplicationStatus,
  ApplicationSummary,
  Job,
  JobRequirements,
  JobStatus,
  Requirement,
  RoleProfile,
  SalaryPeriod,
  ScreeningNarrowing,
  WorkMode,
} from '@/types';

/** One page of openings, and how to ask for the next. */
export interface JobPage {
  items: Job[];
  /** `null` on the last page, the only thing a client needs to know to stop. */
  nextCursor: string | null;
}

export interface JobQuery {
  status?: JobStatus;
  search?: string;
  /** Which list this is: the openings in play, or the ones put away. The API
   * defaults to the live ones, and never mixes the two. */
  archived?: boolean;
  /** `nextCursor` from the page before. */
  cursor?: string;
  /** How many rows to ask for. Left out for the server's own page size. */
  limit?: number;
}

/**
 * The caller's openings, newest first.
 *
 * Keyset pagination, not offset: the cursor is the last id of the previous page
 * (T08.2b). A job created while somebody is reading cannot shunt the next page
 * along and make them see a row twice, or miss one, which is exactly what
 * `?page=2` does on a list that is being added to.
 */
export function fetchJobs(query: JobQuery = {}, signal?: AbortSignal): Promise<JobPage> {
  const params = new URLSearchParams();
  // Only what was asked for: an empty `search` is not the same request as no
  // search, and the API validates what it is given.
  if (query.status) params.set('status', query.status);
  if (query.search) params.set('search', query.search);
  if (query.archived) params.set('archived', 'true');
  if (query.cursor) params.set('cursor', query.cursor);
  if (query.limit !== undefined) params.set('limit', String(query.limit));

  const queryString = params.toString();
  return request<JobPage>(`/jobs${queryString ? `?${queryString}` : ''}`, { signal });
}

/**
 * One opening of the caller's.
 *
 * Rejects with `ApiError` and a 404 both for somebody else's job and for one
 * that never existed, the API answers the same either way on purpose, so that
 * guessing an id cannot be used to find out which ones are real.
 */
export function fetchJob(jobId: string, signal?: AbortSignal): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}`, { signal });
}

/** The opening's form: what `POST /jobs/{id}/review` takes, and `POST /jobs`
 * with a description. Optional fields are left out entirely rather than sent
 * empty: the API rejects an unknown field and treats a blank string as a
 * value somebody meant. */
export interface OpeningDetails {
  title: string;
  department: string;
  location: string;
  workMode: WorkMode;
  /** ISO 3166 code. The currency follows it on the server, never sent. */
  country: string;
  salaryPeriod: SalaryPeriod;
  /** Whole units of the country's currency per `salaryPeriod`. */
  salaryMin: number;
  salaryMax: number;
  experience?: string;
  noticePeriod?: string;
  /** 0–100; the server uses 60 when this is left out. */
  minMatchPercent?: number;
  /** 1 to 200; left out, the interviewer does not negotiate salary. */
  maxHikePercent?: number;
  /** Left out, AI phone screens are on. */
  aiCallsEnabled?: boolean;
  needsWorkRights: boolean;
  sponsorsVisa: boolean;
}

/** What `POST /jobs` accepts: the form and the pasted description. */
export interface NewJob extends OpeningDetails {
  description: string;
}

/**
 * Open a draft from a job description alone (JD-first, 2026-10-05): the file
 * or a few typed lines. The one read of it fills in the form, which comes back
 * on the job once `requirementsStatus` leaves PENDING, for `reviewJob`.
 *
 * Rejects with `ApiError`: 422 for a file that is not a PDF or .docx, 429 past
 * the JD meter, 403 `EMAIL_NOT_VERIFIED`.
 */
export function createDraft(jd: { file: File } | { description: string }): Promise<Job> {
  const formData = new FormData();
  if ('file' in jd) formData.append('file', jd.file);
  else formData.append('description', jd.description);
  return request<Job>('/jobs/drafts', { method: 'POST', formData });
}

/**
 * Save the form of a draft made from a JD, as the HR checked it. This is when
 * it counts against the free plan (403 `FREE_JOB_LIMIT_REACHED` past it), and
 * after it the draft can be published. 409 when it was already saved.
 */
export function reviewJob(jobId: string, details: OpeningDetails): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}/review`, {
    method: 'POST',
    body: details,
  });
}

/**
 * Open a job, as a draft.
 *
 * Rejects with `ApiError`: 422 carrying `fieldErrors` for anything the form got
 * wrong, and 403 `EMAIL_NOT_VERIFIED` when the address has not been confirmed,
 * which is a thing to explain, not a field to highlight.
 */
export function createJob(job: NewJob): Promise<Job> {
  return request<Job>('/jobs', { method: 'POST', body: job });
}

/**
 * Put an opening away, the product's answer to "delete this job".
 *
 * **Nothing is destroyed.** The candidates sent to it, their screenings and
 * their files are all kept, which is what lets the confirmation promise that
 * `restoreJob` brings the opening back whole. The API refuses a real delete on
 * purpose: `applications.job_id` is `ON DELETE RESTRICT`, so tidying a list can
 * never take a hundred CVs with it.
 *
 * Idempotent, archiving one that is already archived is the same job and the
 * same answer, not an error.
 *
 * Rejects with `ApiError` and a 404 both for somebody else's opening and for
 * one that never existed.
 */
export function archiveJob(jobId: string): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}/archive`, { method: 'POST' });
}

/**
 * Move an opening on: publish a draft, pause or resume one, or close it.
 *
 * The server enforces the moves: DRAFT to OPEN or CLOSED, OPEN and HOLD back
 * and forth or to CLOSED, and nothing out of CLOSED, reopening is a new
 * opening. Rejects with `ApiError` 409 `INVALID_STATUS_CHANGE` for a move the
 * job cannot make, and 409 for one that is archived.
 */
export function changeJobStatus(jobId: string, status: 'OPEN' | 'HOLD' | 'CLOSED'): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}`, {
    method: 'PATCH',
    body: { status },
  });
}

/**
 * Change an opening's strictness bar (T39.2). Only which candidates meet it
 * changes; nothing is screened again. Rejects with `ApiError` 422 for a value
 * outside 0–100, and 409 for an opening that is closed or archived.
 */
export function changeMatchBar(jobId: string, minMatchPercent: number): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}`, {
    method: 'PATCH',
    body: { minMatchPercent },
  });
}

/**
 * Switch an opening's AI phone screens on or off. Switching on sends a link to
 * whoever waits in the telephonic round without one; links already sent stay
 * valid either way. Rejects with `ApiError` 409 for an opening that is closed
 * or archived.
 */
export function changeAiCalls(jobId: string, aiCallsEnabled: boolean): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}`, {
    method: 'PATCH',
    body: { aiCallsEnabled },
  });
}

/** Bring an archived opening back into the list, exactly as it was, including
 * its status, since archiving is about the HR's screen and closing is about the
 * hiring. Idempotent, like `archiveJob`. */
export function restoreJob(jobId: string): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}/restore`, { method: 'POST' });
}

/**
 * Attach the job description document.
 *
 * `PUT`, because a job has at most one and sending another replaces it. The
 * browser sets the multipart boundary, which is why the client deliberately
 * does not set `Content-Type` for a `formData` body.
 *
 * Rejects with 422 for a file that is not a PDF or DOCX, decided by reading
 * it, not by its name, and 413 when the request is larger than the server
 * accepts.
 */
export function uploadJd(jobId: string, file: File): Promise<Job> {
  const formData = new FormData();
  formData.append('file', file);
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}/jd`, { method: 'PUT', formData });
}

/**
 * What this opening asks of a candidate, and whether it has been read yet.
 *
 * Its own request rather than a field on the job: the list would weigh down
 * `GET /jobs`, which answers with twenty of them (T13.2).
 */
export function fetchRequirements(jobId: string, signal?: AbortSignal): Promise<JobRequirements> {
  return request<JobRequirements>(`/jobs/${encodeURIComponent(jobId)}/requirements`, { signal });
}

/**
 * Replace the requirements with the HR's own list.
 *
 * `PUT` and the whole list, so a save button that a flaky connection retries
 * leaves the same opening rather than two copies of a requirement. The answer
 * comes back `READY`, which is also what stops an extraction still running
 * from landing on top of the edit (T13.2).
 *
 * Rejects with `ApiError`: 409 `JOB_CLOSED` for an opening that is closed, and
 * 422 whose field names are indexed, `requirements.0.label`.
 */
export function saveRequirements(
  jobId: string,
  requirements: Requirement[],
  profile?: RoleProfile,
): Promise<JobRequirements> {
  return request<JobRequirements>(`/jobs/${encodeURIComponent(jobId)}/requirements`, {
    method: 'PUT',
    // Left out, the profile read from the JD stays.
    body: profile ? { requirements, profile } : { requirements },
  });
}

/** One CV the server took, as `POST /jobs/{id}/applications` reports it. */
export interface AcceptedCv {
  /** Where the file was in the request, how a client matches this back to the
   * file it sent. Two files dragged from two folders can share a name. */
  index: number;
  fileName: string;
  applicationId: string;
  status: string;
}

/** One CV the server would not take, and why. `code` is what a client branches
 * on; `message` is written to be shown to a person as it is. */
export interface RejectedCv {
  index: number;
  fileName: string;
  code: string;
  message: string;
}

/** What became of every file in one batch. */
export interface CvUploadResult {
  accepted: AcceptedCv[];
  rejected: RejectedCv[];
}

/**
 * Send a batch of CVs to an opening, or, with `jobId` null, to none: the
 * jobs list's upload, where the server matches each CV to the opening it fits
 * best (T35.1).
 *
 * **202, and a per-file report.** The rows exist but nothing has screened them
 * yet, and one bad file in a hundred is a line in `rejected` rather than a
 * failed request, so a resolved promise does not mean every file was taken.
 *
 * Rejects with `ApiError` only for what is wrong with the *request*: 403
 * `EMAIL_NOT_VERIFIED` or `FREE_ALLOWANCE_EXHAUSTED`, 404 for an opening that
 * is not the caller's, 409 `JOB_CLOSED`, 422 for no files or too many, and 413
 * when the batch is larger than the server accepts.
 */
export function uploadCvs(jobId: string | null, files: File[]): Promise<CvUploadResult> {
  const formData = new FormData();
  // Repeated under one name, which is what the server reads as a list, and the
  // order they are appended in is the order its `index` counts.
  for (const file of files) formData.append('files', file);
  const path = jobId === null ? '/applications' : `/jobs/${encodeURIComponent(jobId)}/applications`;
  return request<CvUploadResult>(path, { method: 'POST', formData });
}

/** One page of an opening's CVs, and how to ask for the next. */
export interface ApplicationPage {
  items: ApplicationSummary[];
  /** `null` on the last page, the only thing a client needs to know to stop. */
  nextCursor: string | null;
}

/**
 * How a candidate list has been narrowed (T20.1).
 *
 * `decision` is what the engine concluded and `status` is how far the CV has
 * got, different questions, both asked, and they combine with AND. `search` is
 * one term over the candidate, the file name and the parsed skills.
 */
export interface ApplicationQuery {
  limit?: number;
  /** `nextCursor` from the page before. **A cursor belongs to the filters it
   * was issued under**: change one and paging must start again from none. */
  cursor?: string;
  decision?: ScreeningNarrowing;
  status?: ApplicationStatus;
  search?: string;
  sort?: ApplicationSort;
}

/**
 * The CVs sent to one opening, newest first.
 *
 * Keyset-paginated like `GET /jobs`, and cheap on purpose: a screen polls it
 * while a batch is being screened, so it carries no CV text and no parsed data.
 *
 * Rejects with `ApiError` and a 404 both for somebody else's opening and for
 * one that never existed, an empty page would be a different and misleading
 * thing to say.
 */
export function fetchApplications(
  jobId: string,
  options: ApplicationQuery = {},
  signal?: AbortSignal,
): Promise<ApplicationPage> {
  const params = new URLSearchParams();
  if (options.limit !== undefined) params.set('limit', String(options.limit));
  if (options.cursor) params.set('cursor', options.cursor);
  if (options.decision) params.set('decision', options.decision);
  if (options.status) params.set('status', options.status);
  // Only when there is something to search for: an empty term is not the same
  // request as no term, and the API validates what it is given.
  if (options.search) params.set('search', options.search);
  if (options.sort) params.set('sort', options.sort);

  const queryString = params.toString();
  return request<ApplicationPage>(
    `/jobs/${encodeURIComponent(jobId)}/applications${queryString ? `?${queryString}` : ''}`,
    { signal },
  );
}

/**
 * The counts above the candidate list.
 *
 * Its own request rather than a field on the page, because the two answer
 * different questions: the list is what a filter narrows, and these are what
 * the filter gets chosen from. Unfiltered on purpose, a count that shrank as
 * you narrowed would be the size of the page already on screen.
 */
export function fetchApplicationStats(
  jobId: string,
  signal?: AbortSignal,
): Promise<ApplicationStats> {
  return request<ApplicationStats>(`/jobs/${encodeURIComponent(jobId)}/applications/stats`, {
    signal,
  });
}

/** How far one uploaded batch has got: `done` of `total` past screening. */
export interface UploadProgress {
  total: number;
  done: number;
}

/**
 * How many CVs of a batch the worker has finished with, for the upload card's
 * spinner. `applicationIds` are what `uploadCvs` answered with, at most one
 * batch. Ids that are not the caller's are not counted.
 */
export function fetchUploadProgress(
  applicationIds: string[],
  signal?: AbortSignal,
): Promise<UploadProgress> {
  const params = new URLSearchParams();
  for (const id of applicationIds) params.append('ids', id);
  return request<UploadProgress>(`/applications/progress?${params.toString()}`, { signal });
}
