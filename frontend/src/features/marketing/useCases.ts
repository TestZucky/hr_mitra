import { CV_PRICE_RUPEES, FREE_PLAN } from '@/features/plan/payAsYouScan';
import { paths } from '@/routes/paths';
import { SCREENS, type Screen } from './screens';
import { funnel, totalMinutes } from './timeModel';
import { VIDEOS, type Video } from './videos';

/**
 * The pages for one thing HR Mitra does, each written for what people search
 * when they need it: AI resume screening, AI phone screening, bulk resume
 * screening. The front page sells the whole product; these give a search
 * engine one page per need, and the reader the detail the front page leaves
 * out.
 *
 * Every claim is the product's own, as built: PDF and .docx (`documents.py`),
 * 100 CVs an upload, the opening's bar with its 5-point review band (D23),
 * the 10-minute call with 3 attempts and a link alive 10 days
 * (`interview_max_seconds`, `MAX_ATTEMPTS`, `interview_link_days`), the
 * questions the call asks, in order, with no follow-ups of its own
 * (`script.questions_for`, `script.instructions`), and
 * the time and price numbers from `timeModel.ts` and the price list.
 */
export interface UseCase {
  path: string;
  /** What the page is about, as it reads mid-sentence ("How bulk resume
   * screening works"); shown in capitals above the heading. */
  topic: string;
  heading: string;
  lead: string;
  /** The part of the product this page is about, under the heading. */
  screen: Screen;
  /** A video for this page, shown once it is published (`videos.ts`). */
  video?: Video;
  steps: { title: string; body: string }[];
  /** What it does for the HR, in short cards. */
  benefits: { title: string; body: string }[];
  faqs: { question: string; answer: string }[];
}

const SAMPLE = 100;
const stages = funnel(SAMPLE);
const hours = (minutes: number) => `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
/** "12h 10m" of reading and calling by hand for 100 CVs, as on the front page. */
const BY_HAND = hours(totalMinutes(stages, 'manual'));
const WITH_MITRA = `${totalMinutes(stages, 'mitra')} minutes`;

const NO_TRAINING =
  'No. We never sell data, and OpenAI, which runs our AI, does not train on data sent through its API. Candidate data is deleted automatically 180 days after upload.';

export const USE_CASES: UseCase[] = [
  {
    path: paths.aiResumeScreening,
    topic: 'AI resume screening',
    heading: 'AI resume screening that reads every CV, not just the keywords',
    lead: 'Upload your job description and your CVs. HR Mitra reads each resume in full, scores it against what the role needs, and shows you why, line by line.',
    screen: SCREENS.cvScreening,
    steps: [
      {
        title: 'Add the opening',
        body: 'Upload the job description as a PDF or Word file. HR Mitra reads out what the role needs: skills, years of experience, location and certifications, each marked required or preferred.',
      },
      {
        title: 'Upload the CVs',
        body: 'Up to 100 at a time, as PDF or .docx files. Every resume is read in full against the opening.',
      },
      {
        title: 'Get a ranked shortlist',
        body: 'Each candidate gets a match score against your bar. At or above it is a pass, just under it comes to you to review, and the rest are rejected, each with the reasons.',
      },
      {
        title: 'You decide',
        body: 'Override any verdict, including an AI reject. Candidates who pass are sent an AI phone screen link by themselves.',
      },
    ],
    benefits: [
      {
        title: 'Reasons, not just a number',
        body: 'Every score lists what matched and what is missing, with quotes from the CV, so you can check a verdict in seconds.',
      },
      {
        title: 'Your bar, per opening',
        body: 'Set how strict each opening is. Raise or lower the bar and the shortlist re-sorts itself.',
      },
      {
        title: 'Must-haves stay must-haves',
        body: 'Missing a required skill or the experience the role needs can reject a candidate whatever the score. A missing preferred skill is only ever a note.',
      },
      {
        title: 'Unreadable CVs are free',
        body: 'A CV we could not read gives its credit back to your account by itself.',
      },
    ],
    faqs: [
      {
        question: 'How does HR Mitra score a resume?',
        answer:
          "It reads the requirements from your job description, then reads each CV in full and checks it against every one: skills, experience, location and certifications. The score is a match percentage, compared with the opening's bar, and every requirement shows whether the CV meets it and where.",
      },
      {
        question: 'Does the AI reject candidates on its own?',
        answer:
          'It recommends, and you decide. Candidates just under your bar come to you to review rather than being rejected, and you can override any result, including an AI reject.',
      },
      {
        question: 'Which file formats can I upload?',
        answer:
          'PDF and Word (.docx), for both the job description and the CVs. CVs downloaded from Naukri, LinkedIn or your inbox work as long as they are in one of those formats.',
      },
      {
        question: 'Is candidate data used to train the AI?',
        answer: NO_TRAINING,
      },
    ],
  },
  {
    path: paths.aiPhoneScreening,
    topic: 'AI phone screening',
    heading: 'AI phone screening for every shortlisted candidate',
    lead: 'No scheduling and no dialling. Candidates who clear your bar get a link, talk to our AI interviewer when it suits them, and you get a score with the reasons.',
    screen: SCREENS.phoneScreen,
    video: VIDEOS.interview,
    steps: [
      {
        title: 'The link goes out',
        body: 'When a candidate passes the resume screen, we email them a link to their AI phone screen. It stays open for 10 days.',
      },
      {
        title: 'The candidate takes the call',
        body: 'In a browser on their phone or laptop, with a microphone and camera. There is no app to install and no number to dial.',
      },
      {
        title: 'The AI interviews',
        body: 'For up to 10 minutes it asks about their current role and most recent project, four technical questions written from your job description and their CV, why they want a change, their notice period and their current and expected CTC.',
      },
      {
        title: 'You get the result',
        body: 'The call is recorded and transcribed, and scored with the reasons behind it. Shortlist the candidate or reject them, in one click.',
      },
    ],
    benefits: [
      {
        title: 'Questions for each candidate',
        body: "Not one script for everyone: the questions come from the role and from the candidate's own CV, so a strong CV gets tested, not just read.",
      },
      {
        title: 'Hours of calls, done for you',
        body: 'Every shortlisted candidate is phone screened without you on the line, at whatever hour they choose to take the call.',
      },
      {
        title: 'Know who took the call',
        body: 'Photos are taken during the call, so you can check the person on the call is the person on the CV.',
      },
      {
        title: 'Fair to candidates',
        body: 'Up to three attempts if a call drops or goes wrong, and a link that waits 10 days for them.',
      },
    ],
    faqs: [
      {
        question: 'Is it a real phone call?',
        answer:
          'It is a voice call in the browser rather than over the phone network: the candidate opens the link and talks, and the AI talks back. Nobody needs a phone number, and it works on a phone or a laptop.',
      },
      {
        question: 'What does the AI ask?',
        answer:
          "About their current role and their most recent project, then four technical questions written from your job description and the candidate's CV: three on the skills the role needs and one scenario from the job. Then why they want a change, their notice period, and their current and expected CTC. Every candidate is asked every question, in the same order.",
      },
      {
        question: 'Can a candidate retake the call?',
        answer:
          'A call that drops or goes wrong can be restarted, up to three attempts, and a restart asks new technical questions. Each call lasts at most 10 minutes.',
      },
      {
        question: 'Does the AI decide who gets hired?',
        answer:
          'No. You get the recording, the transcript and a score with its reasons, and you decide who moves on, including overriding the AI.',
      },
    ],
  },
  {
    path: paths.bulkResumeScreening,
    topic: 'bulk resume screening',
    heading: 'Bulk resume screening for high-volume hiring',
    lead: `When an opening brings in hundreds of CVs, upload them 100 at a time. HR Mitra reads every one and ranks them against the role. ${SAMPLE} CVs take about ${BY_HAND} to read and phone screen by hand, and about ${WITH_MITRA} of your time here.`,
    screen: SCREENS.candidates,
    steps: [
      {
        title: 'Create the opening',
        body: 'Upload the job description. The requirements are read out of it for you to check.',
      },
      {
        title: 'Drop in the CVs',
        body: 'Up to 100 PDF or .docx files in one upload, and as many uploads as the opening needs.',
      },
      {
        title: 'Everyone is ranked',
        body: 'Every CV is scored against the opening and sorted into pass, review and reject, with the reasons.',
      },
      {
        title: 'The top fits are phone screened',
        body: 'Candidates who pass get an AI phone screen by themselves, so the shortlist you meet is already screened twice.',
      },
    ],
    benefits: [
      {
        title: 'Nothing left at the bottom of the pile',
        body: `${SAMPLE} of ${SAMPLE} CVs read in full, not skimmed, so a strong candidate who applied late is not missed.`,
      },
      {
        title: 'From any source',
        body: 'CVs from Naukri, LinkedIn, email or your careers page, as long as they are PDF or Word files.',
      },
      {
        title: 'The whole funnel in one place',
        body: 'See every candidate for an opening, from screened to phone screened to shortlisted.',
      },
      {
        title: 'Priced per CV',
        body: `Start free with ${FREE_PLAN.cvs} CVs. After that, Pay As You Scan (coming soon) is ₹${CV_PRICE_RUPEES} a CV.`,
      },
    ],
    faqs: [
      {
        question: 'How many resumes can I upload at once?',
        answer:
          'Up to 100 in one upload, and you can upload as many batches to an opening as you need.',
      },
      {
        question: 'How long does bulk screening take?',
        answer: `A batch is screened within minutes, with nobody watching. For one role and ${SAMPLE} CVs, your own time comes to about ${WITH_MITRA}, against about ${BY_HAND} by hand.`,
      },
      {
        question: 'What does it cost?',
        answer: `Starting is free: ${FREE_PLAN.cvs} CVs, ${FREE_PLAN.openings} openings and ${FREE_PLAN.calls} AI phone screens, no credit card. After that, Pay As You Scan (coming soon) charges ₹${CV_PRICE_RUPEES} a CV, and credits never expire.`,
      },
      {
        question: 'Is candidate data used to train the AI?',
        answer: NO_TRAINING,
      },
    ],
  },
];

export function findUseCase(path: string): UseCase | undefined {
  return USE_CASES.find((page) => page.path === path);
}
