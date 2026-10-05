import type { ComponentType } from 'react';
import { paths } from '@/routes/paths';
import { PhoneScreeningQuestions } from './content/PhoneScreeningQuestions';
import { PreScreeningQuestions } from './content/PreScreeningQuestions';
import { ReduceTimeToHire } from './content/ReduceTimeToHire';
import { ResumeScreeningChecklist } from './content/ResumeScreeningChecklist';
import { ScreenFresherResumes } from './content/ScreenFresherResumes';
import { ShortlistResumesFast } from './content/ShortlistResumesFast';
import { WriteJobDescription } from './content/WriteJobDescription';

/**
 * The guides under /guides: long-form answers to what HR people search for
 * while hiring, each one a page the build renders for search
 * (`routes/seo.ts`). A guide added here also needs its address in
 * `public/sitemap.xml`; `routes/seo.test.ts` fails until it is there.
 *
 * Every guide says only what is true: numbers are arithmetic from the times
 * it states, and what it says HR Mitra does is the product as built.
 */
export interface Guide {
  slug: string;
  path: string;
  /** The page's heading. */
  title: string;
  /** The `<title>`, written for the search result. */
  seoTitle: string;
  description: string;
  /** ISO date, shown on the page and in the structured data. */
  published: string;
  /** ISO date of the last real change to the guide's words, if any since it
   * was published. */
  updated?: string;
  /** Reading time, at about 220 words a minute. */
  minutes: number;
  Body: ComponentType;
}

function guide(entry: Omit<Guide, 'path'>): Guide {
  return { ...entry, path: `${paths.guides}/${entry.slug}` };
}

export const GUIDES: Guide[] = [
  guide({
    slug: 'how-to-write-a-job-description',
    title: 'How to write a job description that gets better CVs',
    seoTitle: 'How to Write a Job Description That Gets Better CVs · HR Mitra',
    description:
      'Write a job description that brings fewer, better CVs: start from the work, keep three to five checkable must-haves, and state location, notice and salary.',
    published: '2026-10-05',
    minutes: 3,
    Body: WriteJobDescription,
  }),
  guide({
    slug: 'how-to-screen-fresher-resumes',
    title: 'How to screen fresher resumes',
    seoTitle: 'How to Screen Fresher Resumes for Entry-Level Hiring · HR Mitra',
    description:
      'How to screen fresher resumes for campus and entry-level hiring: what counts as evidence without work experience, what not to over-weigh, and a fair process.',
    published: '2026-10-05',
    minutes: 3,
    Body: ScreenFresherResumes,
  }),
  guide({
    slug: 'pre-screening-questions',
    title: 'Pre-screening questions to ask every candidate',
    seoTitle: 'Pre-Screening Questions to Ask Every Candidate · HR Mitra',
    description:
      'Ten pre-screening questions for every candidate: notice period, current and expected CTC, location, reason for change and experience, plus what never to ask.',
    published: '2026-10-05',
    minutes: 3,
    Body: PreScreeningQuestions,
  }),
  guide({
    slug: 'reduce-time-to-hire',
    title: 'How to cut time to hire at the screening stage',
    seoTitle: 'How to Reduce Time to Hire at the Screening Stage · HR Mitra',
    description:
      'Where the days go between application and offer, and six ways to win them back at the screening stage: daily batches, a knock-out pass, no phone tag.',
    published: '2026-10-05',
    minutes: 3,
    Body: ReduceTimeToHire,
  }),
  guide({
    slug: 'how-to-shortlist-resumes-fast',
    title: 'How to shortlist 200 resumes in a day',
    seoTitle: 'How to Shortlist 200 Resumes in a Day · HR Mitra',
    description:
      'Screen 200 resumes in one working day: write the must-haves first, run a quick knock-out pass, score the rest with evidence, and keep every decision consistent.',
    published: '2026-10-04',
    minutes: 4,
    Body: ShortlistResumesFast,
  }),
  guide({
    slug: 'phone-screening-questions-software-engineers',
    title: 'Phone screening questions for software engineers',
    seoTitle: 'Phone Screening Questions for Software Engineers · HR Mitra',
    description:
      'Ten phone screening questions for software engineer roles, what strong and weak answers sound like, and how to score a 15-minute screen fairly.',
    published: '2026-10-04',
    minutes: 5,
    Body: PhoneScreeningQuestions,
  }),
  guide({
    slug: 'resume-screening-checklist',
    title: 'Resume screening checklist for HR teams',
    seoTitle: 'Resume Screening Checklist for HR Teams · HR Mitra',
    description:
      'A practical resume screening checklist: what to settle before you start, what to check on every CV, red flags worth a question, and how to keep screening fair.',
    published: '2026-10-04',
    minutes: 3,
    Body: ResumeScreeningChecklist,
  }),
];

/** When the guide last changed: its sitemap date and `dateModified`. */
export function guideModified(guide: Guide): string {
  return guide.updated ?? guide.published;
}

export function findGuide(path: string): Guide | undefined {
  return GUIDES.find((entry) => entry.path === path);
}

const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

/** "4 October 2026", from the ISO date as written, so the build and every
 * browser show the same text whatever their time zone. */
export function publishedOn(iso: string): string {
  const [year, month, day] = iso.split('-').map(Number);
  return `${day} ${MONTHS[month - 1]} ${year}`;
}
