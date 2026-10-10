import { FREE_PLAN } from '@/features/plan/payAsYouScan';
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
 * The last two are the same product for one kind of hiring: IT and software
 * roles, and recruitment agencies screening for their clients.
 *
 * Every claim is the product's own, as built: PDF and .docx (`documents.py`),
 * 100 CVs an upload, the opening's bar with its 5-point review band (D23),
 * the 10-minute call with 3 attempts and a link alive 10 days
 * (`interview_max_seconds`, `MAX_ATTEMPTS`, `interview_link_days`), the
 * questions the call asks, in order, with no follow-ups of its own
 * (`script.questions_for`, `script.instructions`), projects counted as
 * evidence and experience counted from the CV's dates (`read_cv.v1.md`), and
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
        body: 'Upload the job description as a PDF or Word file, or type a few lines about the role. HR Mitra fills in the opening for you to check, salary by the month or the year included, and reads out what the role needs: skills, years of experience, location and certifications, each marked required or preferred.',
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
        body: 'For up to 10 minutes it asks about their current role and a recent piece of their work, four questions about the work written from your job description and their CV, why they want a change, their notice period and their current and expected salary.',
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
          "About their current role and a recent piece of their work, then four questions about the work written from your job description and the candidate's CV: three on the skills the role needs and one scenario from the job, in the role's own terms, so a cook is asked about cooking and a developer about code. Then why they want a change, their notice period, and their current and expected salary. Every candidate is asked every question, in the same order.",
      },
      {
        question: 'Can a candidate retake the call?',
        answer:
          'A call that drops or goes wrong can be restarted, up to three attempts, and a restart asks new questions about the work. Each call lasts at most 10 minutes.',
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
        body: 'Upload the job description, or type a few lines about the role. The opening and its requirements are filled in from it for you to check.',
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
        body: `Start free with ${FREE_PLAN.cvs} CVs. After that, Pay As You Scan (coming soon) charges only for the CVs you screen.`,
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
        answer: `Starting is free: ${FREE_PLAN.cvs} CVs, ${FREE_PLAN.openings} openings and ${FREE_PLAN.calls} AI phone screens, no credit card. After that, Pay As You Scan (coming soon) charges only for the CVs you screen, and credits never expire.`,
      },
      {
        question: 'Is candidate data used to train the AI?',
        answer: NO_TRAINING,
      },
    ],
  },
  {
    path: paths.itHiring,
    topic: 'AI screening for IT hiring',
    heading: 'AI resume and phone screening for IT and software hiring',
    lead: 'Tech openings bring in hundreds of CVs that all list the same languages and frameworks. HR Mitra checks each one for the skills your role needs, with the lines from the CV that show them, then asks shortlisted developers technical questions written from your JD and their CV.',
    screen: SCREENS.cvScreening,
    steps: [
      {
        title: 'Add the tech opening',
        body: 'Upload the job description. HR Mitra fills in the opening and reads out the skills, the years of experience, the location and any certifications, each marked required or preferred, for you to check.',
      },
      {
        title: 'Upload the developer CVs',
        body: 'Up to 100 PDF or .docx files at a time, from Naukri, LinkedIn, referrals or your inbox.',
      },
      {
        title: 'Skills checked against the work',
        body: 'Every requirement is matched with a quote from the CV. Projects count as evidence, and years of experience are added up from the dates of the roles that used the skill.',
      },
      {
        title: 'A technical phone screen',
        body: 'Developers who pass get a 10-minute AI phone screen in their browser: three questions on the skills the role needs and one scenario from the job, written for them.',
      },
    ],
    benefits: [
      {
        title: 'Past the keyword list',
        body: 'A CV that lists Kubernetes is not a CV that shows Kubernetes. Each match quotes the line that proves it, so you see which is which.',
      },
      {
        title: 'Years that add up',
        body: '"4 years of Java" is counted from the dated roles where Java was used, not from the total length of the career.',
      },
      {
        title: 'Certifications held, not implied',
        body: 'A required certification matches only where the CV claims it. Years of cloud work are not the certificate.',
      },
      {
        title: 'Technical questions without an engineer',
        body: 'You do not need a developer on every first call. The AI asks the questions, and you get the recording, the transcript and a score with its reasons.',
      },
    ],
    faqs: [
      {
        question: 'Can HR Mitra screen developer resumes without a technical recruiter?',
        answer:
          'Yes, that is what it is for. It checks each CV against the skills and experience in your job description and quotes the lines behind every match, so a non-technical recruiter can see why a candidate passed or not.',
      },
      {
        question: 'What technical questions does the AI ask?',
        answer:
          "Four, written from your job description and the candidate's CV: three on the skills the role needs and one scenario from the job. It also asks about their current role and a recent piece of their work, why they want a change, their notice period and their current and expected CTC.",
      },
      {
        question: 'Does it count side projects and open-source work?',
        answer:
          'Yes. Side projects, open-source work and study projects count as evidence of a skill, the same as a job does. Years of experience are counted only from dated roles.',
      },
      {
        question: 'Is candidate data used to train the AI?',
        answer: NO_TRAINING,
      },
    ],
  },
  {
    path: paths.recruitmentAgencies,
    topic: 'AI screening for recruitment agencies',
    heading: 'AI candidate screening for recruitment agencies and consultants',
    lead: 'Send clients a screened shortlist faster. Open each client role in HR Mitra, upload the CVs from your database and job boards, and get every one read, scored and phone screened before you pick up the phone.',
    screen: SCREENS.candidates,
    steps: [
      {
        title: 'One opening per client role',
        body: "Upload the client's job description. Each opening has its own requirements and its own bar, so one client's must-haves never leak into another's.",
      },
      {
        title: 'Upload from every source',
        body: 'CVs from your own database, Naukri, LinkedIn or referrals, up to 100 PDF or .docx files at a time.',
      },
      {
        title: 'Screened and phone screened',
        body: 'Every CV is scored against the role and sorted into pass, review and reject. Candidates who pass get an AI phone screen link by themselves.',
      },
      {
        title: 'Send the shortlist',
        body: 'For each candidate you have the match reasons and the phone screen recording, transcript and score, ready for your submission to the client.',
      },
    ],
    benefits: [
      {
        title: 'More roles per recruiter',
        body: 'The reading and the first calls happen without you, so each recruiter can work more client roles at once.',
      },
      {
        title: 'Reasons you can forward',
        body: 'Every verdict comes with what matched and what is missing, quoted from the CV, which makes it easy to explain a shortlist to a client.',
      },
      {
        title: 'Notice period and CTC up front',
        body: 'The AI phone screen asks every candidate their notice period and their current and expected CTC, the first things a client asks.',
      },
      {
        title: 'Paid per CV, no seat licence',
        body: `Start free with ${FREE_PLAN.cvs} CVs and ${FREE_PLAN.openings} openings. After that, Pay As You Scan (coming soon) charges only for the CVs you screen, with credits that never expire.`,
      },
    ],
    faqs: [
      {
        question: 'Can I screen candidates for several clients?',
        answer: `Yes. Each client role is its own opening, with its own job description, requirements and bar. The free plan includes ${FREE_PLAN.openings} openings.`,
      },
      {
        question: 'Does the AI phone screen ask about notice period and CTC?',
        answer:
          'Yes. After the questions on their current role, a recent piece of their work and four questions about the work from the job description and their CV, it asks why they want a change, their notice period, and their current and expected CTC.',
      },
      {
        question: 'Can I override the AI before submitting to a client?',
        answer:
          'Always. The AI recommends and you decide: candidates just under the bar come to you to review, and you can override any result, including an AI reject.',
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
