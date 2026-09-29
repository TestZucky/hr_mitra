import { ApiError } from '@/lib/api';
import { sendRecording } from './api';
import { forgetRecording, keepRecording, type Recording } from './keptRecording';

/**
 * Getting a finished call's recording to the server (2026-09-29). A failed
 * send is **our failure, not the candidate's**, so it is kept in this browser
 * first, tried again by itself before the candidate is asked to, and sent from
 * the browser the next time the link is opened if it still has not gone.
 */

// Waits between tries: a moment, a short drop, then a longer one.
export const RETRY_DELAYS_MS = [2_000, 5_000, 15_000];

const sleep = (ms: number) => new Promise<void>((resolve) => window.setTimeout(resolve, ms));

/** The server already has a completed call on this link: this upload, sent
 * before an answer was lost, or the call completed from what it heard. */
function alreadySaved(cause: unknown): boolean {
  return cause instanceof ApiError && cause.code === 'INTERVIEW_COMPLETED';
}

/** Worth trying again: no answer, the server's own failure, or too many. */
function retryable(cause: unknown): boolean {
  if (!(cause instanceof ApiError)) return true;
  return cause.isNetworkFailure || cause.status >= 500 || cause.status === 429;
}

/** Send the recording, trying again by itself. Resolves once the server has
 * it; rejects when it could not be sent, still kept for a later try unless
 * the server refused it for good. */
export async function deliverRecording(
  token: string,
  recording: Recording,
  wait: (ms: number) => Promise<void> = sleep,
): Promise<void> {
  await keepRecording(token, recording);
  for (let attempt = 0; ; attempt += 1) {
    try {
      await sendRecording(token, recording);
      break;
    } catch (cause) {
      if (alreadySaved(cause)) break;
      if (!retryable(cause)) {
        await forgetRecording(token);
        throw cause;
      }
      if (attempt >= RETRY_DELAYS_MS.length) throw cause;
      await wait(RETRY_DELAYS_MS[attempt]);
    }
  }
  await forgetRecording(token);
}
