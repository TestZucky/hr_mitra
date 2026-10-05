import { request } from '@/lib/api';
import { apiBaseUrl } from '@/lib/env';
import type {
  ApplicationDetail,
  ApplicationSort,
  ApplicationStatus,
  ApplicationSummary,
  AttentionCounts,
  AttentionPile,
  CandidateSummary,
  HrVerdict,
  Interview,
  InterviewNarrowing,
  ScreeningNarrowing,
} from '@/types';

/**
 * One CV of the caller's, with the screening that stands and every one before it.
 *
 * Rejects with `ApiError` and a 404 both for somebody else's application and
 * for one that never existed, the API answers the same either way on purpose,
 * so that guessing an id cannot be used to find out which ones are real.
 */
export function fetchApplication(
  applicationId: string,
  signal?: AbortSignal,
): Promise<ApplicationDetail> {
  return request<ApplicationDetail>(`/applications/${encodeURIComponent(applicationId)}`, {
    signal,
  });
}

/** Where to fetch a CV from, and what the browser should save it as. */
export interface CvDownload {
  /** Signed and short-lived, so it is asked for when the HR clicks rather than
   * minted with the page, one made at page load stops working while the tab
   * sits open. */
  url: string;
  fileName: string;
}

/**
 * A link to this candidate's CV.
 *
 * Its own request, made on the click, because the URL expires and because
 * asking is the thing the server records: a CV is the personal data this
 * product holds, and a trail saying who opened one is what an erasure request
 * is answered with (T19.1).
 */
export function fetchCvDownload(applicationId: string): Promise<CvDownload> {
  return request<CvDownload>(`/applications/${encodeURIComponent(applicationId)}/cv`);
}

/**
 * Delete this candidate from their opening: the CV, the screening and any call
 * recording. Credits already spent on them are not given back.
 *
 * Rejects with `ApiError`: 409 while the CV is still being screened, 404 for
 * one that is not the caller's.
 */
export function deleteApplication(applicationId: string): Promise<void> {
  return request<void>(`/applications/${encodeURIComponent(applicationId)}`, {
    method: 'DELETE',
  });
}

/**
 * What the HR decided about this candidate.
 *
 * `expectedUpdatedAt` is the `updatedAt` from the copy they were looking at,
 * and sending it is not ceremony: the same person may have the candidate open
 * in two tabs, and without it the second decision overwrites the first with
 * nothing to show it happened, which, for "reject this candidate", is the
 * worst thing to lose quietly.
 *
 * Rejects with `ApiError`: **409 `STALE_APPLICATION`** when the row has moved
 * since, whose message is written to be shown as it is, and 404 for a CV that
 * is not the caller's.
 *
 * Answers with the whole application as it now stands, history included, so the
 * page that decided needs no second request, and it carries a fresh token, so
 * an HR who changes their mind immediately is not made to reload first.
 */
export function decide(
  applicationId: string,
  decision: HrVerdict,
  expectedUpdatedAt: string,
): Promise<ApplicationDetail> {
  return request<ApplicationDetail>(`/applications/${encodeURIComponent(applicationId)}/decision`, {
    method: 'PUT',
    body: { decision, expectedUpdatedAt },
  });
}

/**
 * Write the questions for a first call with this candidate, and keep them.
 *
 * The model is asked in the request, so this takes a few seconds; asking again
 * writes a new set over the old one. Answers with the whole application as it
 * now stands, questions included, like `decide`.
 *
 * Rejects with `ApiError`: **409** while the CV is still being screened, or
 * for one in no opening or with no text; **503 `QUESTIONS_UNAVAILABLE`** when
 * the model did not answer, nothing was written, and pressing again is the
 * whole of what to do; **429** past the hourly limit.
 */
export function writePrescreenQuestions(applicationId: string): Promise<ApplicationDetail> {
  return request<ApplicationDetail>(
    `/applications/${encodeURIComponent(applicationId)}/prescreen-questions`,
    { method: 'POST' },
  );
}

/**
 * Put a CV back through the AI analysis from the start, for one that could not
 * be read, where the cause may have been passing (the model not answering).
 * Answers with the row as it now stands, back in the queue.
 *
 * Rejects with `ApiError`: **409** while it is already being analysed or once
 * the HR has decided; **403** until the HR's address is confirmed; **429** past
 * the hourly limit.
 */
export function retryScreening(applicationId: string): Promise<ApplicationSummary> {
  return request<ApplicationSummary>(
    `/applications/${encodeURIComponent(applicationId)}/screening/retry`,
    { method: 'POST' },
  );
}

/** The candidate's newest interview (D21), or null when none has been sent. */
export function fetchInterview(
  applicationId: string,
  signal?: AbortSignal,
): Promise<Interview | null> {
  return request<Interview | null>(`/applications/${encodeURIComponent(applicationId)}/interview`, {
    signal,
  });
}

/** A new link for the candidate; the old one stops working. Rejects 409 for a
 * candidate not in the telephonic round, or with no email address. */
export function resendInterview(applicationId: string): Promise<Interview> {
  return request<Interview>(`/applications/${encodeURIComponent(applicationId)}/interview`, {
    method: 'POST',
  });
}

/** Where the call's recording streams from, for an `<audio>` element. Through
 * the API, which records every play. */
export function interviewRecordingUrl(applicationId: string): string {
  return `${apiBaseUrl}/applications/${encodeURIComponent(applicationId)}/interview/recording`;
}

/** One camera photo from the candidate's calls (2026-09-29), by its place in
 * `photoCount`. Served through the API, and every view is audit-logged. */
export function interviewPhotoUrl(applicationId: string, index: number): string {
  return `${apiBaseUrl}/applications/${encodeURIComponent(applicationId)}/interview/photos/${index}`;
}

/** The value of the opening filter that means "matched none", the API's own. */
export const NO_OPENING = 'none';

/** What the list across openings can be narrowed to (T37). `opening` is a job
 * id, or `'none'` for the CVs that matched no opening; left out, it is all. */
export interface CandidateQuery {
  opening?: string;
  decision?: ScreeningNarrowing;
  status?: ApplicationStatus;
  interview?: InterviewNarrowing;
  /** Only openings open or on hold and not archived, and CVs in none: what
   * the overview counts. */
  active?: boolean;
  /** Leave out the candidates marked done in this overview pile. */
  undone?: AttentionPile;
  /** Name, email, file name or skill, the same box an opening's list has. */
  search?: string;
  sort?: ApplicationSort;
  cursor?: string;
  /** How many rows to ask for; the server's own page size when left out. */
  limit?: number;
}

export interface CandidatePage {
  items: CandidateSummary[];
  nextCursor: string | null;
}

/**
 * Every candidate of the caller's, across every opening, newest first, each
 * with the opening they are in.
 *
 * Rejects with `ApiError` 404 for an `opening` that is not the caller's, and
 * 422 for one that is neither an id nor `'none'`.
 */
export function fetchCandidates(
  query: CandidateQuery = {},
  signal?: AbortSignal,
): Promise<CandidatePage> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value) params.set(key, String(value));
  }
  const queryString = params.toString();
  return request<CandidatePage>(`/applications${queryString ? `?${queryString}` : ''}`, {
    signal,
  });
}

/** What is waiting on the HR across every opening still in use, for the
 * overview. */
export function fetchAttention(signal?: AbortSignal): Promise<AttentionCounts> {
  return request<AttentionCounts>('/applications/attention', { signal });
}

/** Every overview pile, for reading one out of an address. */
export const ATTENTION_PILES: readonly AttentionPile[] = [
  'TO_REVIEW',
  'INTERVIEW_TO_DECIDE',
  'EXPIRED_INTERVIEW',
  'NO_AI_CALL',
  'SHORTLISTED',
  'UNREADABLE',
];

/** Everyone in this overview pile now stops counting there, until they move
 * into another. The candidates themselves are not moved. */
export function markAttentionDone(pile: AttentionPile): Promise<void> {
  return request<void>(`/applications/attention/${pile}/done`, { method: 'POST' });
}
