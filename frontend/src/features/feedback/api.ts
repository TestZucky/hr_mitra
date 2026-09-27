import { request } from '@/lib/api';

/**
 * Reports, ratings and the contact form. Everything here is kept by the API
 * and, in dev and prod, emailed to the product owner.
 */

/** What an HR can report on, the places a model's answer can be wrong. */
export type ReportTopic =
  | 'JOB_EXTRACTION'
  | 'CV_EXTRACTION'
  | 'CV_SCREENING'
  | 'PRESCREEN_QUESTIONS'
  | 'INTERVIEW'
  | 'GENERAL';

/** What the contact form offers, and the candidate's report from a call. */
export type ContactTopic = 'GENERAL' | 'COMPLAINT' | 'PRIVACY' | 'BILLING' | 'INTERVIEW_CALL';

export interface Report {
  topic: ReportTopic;
  /** The opening for `JOB_EXTRACTION`, the application for the rest, none for `GENERAL`. */
  subjectId?: string;
  /** One of the buttons, so a report does not need typing. */
  reason?: string;
  message?: string;
}

/** Rejects with `ApiError`: 404 for a subject that is not the caller's, 422
 * when neither a reason nor a message was given, 429 after too many. */
export async function sendReport(report: Report): Promise<void> {
  await request<void>('/feedback/reports', {
    method: 'POST',
    body: { ...report, page: window.location.pathname },
  });
}

/** The milestone (CVs sent) to ask for a rating about now, or `null`. */
export async function fetchRatingPrompt(): Promise<number | null> {
  const prompt = await request<{ milestone: number | null }>('/feedback/rating-prompt');
  return prompt.milestone;
}

/** 1 to 5, or `null` for "not now", which is not asked again. */
export async function sendRating(milestone: number, rating: number | null): Promise<void> {
  await request<void>('/feedback/ratings', { method: 'POST', body: { milestone, rating } });
}

export interface ContactMessage {
  topic: ContactTopic;
  name?: string;
  email?: string;
  message: string;
  /** From the interview page: the API turns it into the interview's id. */
  interviewToken?: string;
}

/** Rejects with `ApiError`: 422 for an address that is not one, 429 after too many. */
export async function sendContact(contact: ContactMessage): Promise<void> {
  // Not the page on the interview's link: its path is the candidate's token.
  const page = contact.interviewToken ? undefined : window.location.pathname;
  await request<void>('/feedback/contact', { method: 'POST', body: { ...contact, page } });
}
