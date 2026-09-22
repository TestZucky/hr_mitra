import { request } from '@/lib/api';
import type { ApplicationDetail } from '@/types';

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
