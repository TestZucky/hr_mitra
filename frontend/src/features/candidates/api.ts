import { request } from '@/lib/api';
import type { ApplicationDetail, HrVerdict } from '@/types';

/**
 * One CV of the caller's, with the screening that stands and every one before it.
 *
 * Rejects with `ApiError` and a 404 both for somebody else's application and
 * for one that never existed — the API answers the same either way on purpose,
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
   * minted with the page — one made at page load stops working while the tab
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
 * What the HR decided about this candidate.
 *
 * `expectedUpdatedAt` is the `updatedAt` from the copy they were looking at,
 * and sending it is not ceremony: the same person may have the candidate open
 * in two tabs, and without it the second decision overwrites the first with
 * nothing to show it happened — which, for "reject this candidate", is the
 * worst thing to lose quietly.
 *
 * Rejects with `ApiError`: **409 `STALE_APPLICATION`** when the row has moved
 * since, whose message is written to be shown as it is, and 404 for a CV that
 * is not the caller's.
 *
 * Answers with the whole application as it now stands, history included, so the
 * page that decided needs no second request — and it carries a fresh token, so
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
