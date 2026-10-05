import { CV_PRICE_RUPEES, FREE_PLAN } from '@/features/plan/payAsYouScan';

/**
 * The questions every HR user asks before signing up, each answer hidden until
 * asked for. The facts are the product's own: the call length and link life
 * are `interview_max_seconds` and `interview_link_days`, the 180 days is the
 * privacy policy's retention, and the plan numbers come from the price list.
 *
 * Its own module because the build reads it too: the front page's FAQ
 * structured data is these same answers, and search engines want the two to
 * match word for word.
 */
export const FAQS = [
  {
    question: 'What is AI resume screening?',
    answer:
      'Software reads each resume against the job description and ranks candidates by how well they fit, so HR does not have to read every CV by hand. HR Mitra reads every CV in full rather than matching keywords, and shows the lines from the CV behind each score.',
  },
  {
    question: 'Can I screen resumes in bulk?',
    answer:
      'Yes. Upload up to 100 CVs at a time as PDF or Word (.docx) files, whether they came from Naukri, LinkedIn, email or your careers page. Every one is screened against your opening and the ranked shortlist is ready in minutes.',
  },
  {
    question: 'How does the AI phone screen work?',
    answer:
      'When a candidate clears your bar, we email them a link. They open it in a browser on their phone or laptop and talk to our AI interviewer for up to 10 minutes. It asks about their current role and a recent piece of their work, four questions about the work written from your job description and their CV, why they want a change, their notice period and their current and expected salary. The call is recorded and transcribed, and you get a score with the reasons behind it.',
  },
  {
    question: 'Does HR Mitra work for non-tech roles?',
    answer:
      "Yes, any role you hire for: cooks, drivers, sales, nurses, accountants as well as developers. Upload the job description or just type a few lines about the role, set the salary by the month or the year, and the screening and the AI phone screen ask about the work in the role's own terms.",
  },
  {
    question: 'How does HR Mitra decide who fits?',
    answer:
      'Every CV is read in full and scored against your opening. Candidates at or above your bar pass, the ones just below it come to you to review, and the rest are rejected. Each decision shows its reasons with quotes from the CV, so you can check it in seconds.',
  },
  {
    question: 'Does the AI make the hiring decision?',
    answer:
      'No. The AI recommends, you decide. You can override any result, including an AI reject, and nobody is hired or turned away without you.',
  },
  {
    question: 'What does a candidate need for the call?',
    answer:
      'Just a browser with a microphone and camera. There is no app to install and no number to dial. The link stays open for 10 days, so they can take the call when it suits them.',
  },
  {
    question: 'What does it cost?',
    answer: `Starting is free: ${FREE_PLAN.cvs} CVs, ${FREE_PLAN.openings} openings and ${FREE_PLAN.calls} AI phone screens, no credit card. After that, Pay As You Scan (coming soon) charges ₹${CV_PRICE_RUPEES} a CV, and credits you buy never expire.`,
  },
  {
    question: 'Is HR Mitra built for HR teams in India?',
    answer:
      'Yes. It is made for HR teams and recruiters hiring in India, with prices in rupees, and the AI phone screen works in any browser, on a phone or a laptop.',
  },
  {
    question: 'Is candidate data safe?',
    answer:
      'Candidate data is deleted automatically 180 days after upload: the CV, the details read from it, and any interview recording and photos. We never sell data, and OpenAI, which runs our AI, does not train on data sent through its API. The full details are in our privacy policy.',
  },
];
