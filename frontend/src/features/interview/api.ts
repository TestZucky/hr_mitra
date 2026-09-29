import { request } from '@/lib/api';
import type { PublicInterview, StartedInterview } from '@/types';

/**
 * The candidate's side of the interview (D21). No session: the token in the
 * path is the candidate's only credential.
 */

const base = (token: string) => `/interviews/${encodeURIComponent(token)}`;

/** What the page shows before anything starts, including why a link no longer
 * works. Rejects 404 for a link that never was. */
export function fetchPublicInterview(
  token: string,
  signal?: AbortSignal,
): Promise<PublicInterview> {
  return request<PublicInterview>(base(token), { signal });
}

/** Consent, and a session for one attempt. */
export function startInterview(token: string): Promise<StartedInterview> {
  return request<StartedInterview>(`${base(token)}/start`, {
    method: 'POST',
    body: { consent: true },
  });
}

/** The page's WebRTC offer; our server opens the call with it, once per
 * started attempt, and answers with OpenAI's reply. Rejects 409 for an attempt
 * that is not started or already connected. */
export function openInterviewCall(token: string, sdp: string): Promise<{ answerSdp: string }> {
  return request<{ answerSdp: string }>(`${base(token)}/call`, {
    method: 'POST',
    body: { sdp },
  });
}

/** The completed call: both voices, the candidate's alone, and when each
 * question began. Only ever sent for a call that finished. */
export function sendRecording(
  token: string,
  recording: { call: Blob; microphone: Blob; questionMarks: number[] },
): Promise<void> {
  const form = new FormData();
  form.append('call', recording.call, `call.${extensionOf(recording.call)}`);
  form.append(
    'microphone',
    recording.microphone,
    `microphone.${extensionOf(recording.microphone)}`,
  );
  form.append('question_marks', JSON.stringify(recording.questionMarks));
  return request<void>(`${base(token)}/recording`, { method: 'POST', formData: form });
}

/** One camera photo from the call under way (2026-09-29). Best effort: the
 * page sends it and moves on, whatever the answer. */
export function sendPhoto(token: string, photo: Blob): Promise<void> {
  const form = new FormData();
  form.append('photo', photo, 'photo.jpg');
  return request<void>(`${base(token)}/photo`, { method: 'POST', formData: form });
}

function extensionOf(blob: Blob): string {
  if (blob.type.includes('ogg')) return 'ogg';
  if (blob.type.includes('mp4')) return 'm4a';
  return 'webm';
}
