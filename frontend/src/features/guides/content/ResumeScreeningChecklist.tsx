import { Link } from 'react-router';
import { ScreenFigure } from '@/features/marketing/components/ScreenFigure';
import { SCREENS } from '@/features/marketing/screens';
import { paths } from '@/routes/paths';

/**
 * What it says HR Mitra does is the product as built: requirements read from
 * the job description and marked required or preferred, a missing required
 * one able to reject and a preferred one never, quotes from the CV, the
 * opening's bar and the review band just under it, the HR's override, and
 * candidate data deleted 180 days after upload (privacy policy).
 */
export function ResumeScreeningChecklist() {
  return (
    <>
      <p>
        Screening goes fastest, and stays fair, when every CV is checked against the same short
        list. Use the checklist below as it is, or adapt it to your openings. Settle the first part
        once per opening, then run the second part on every CV.
      </p>

      <h2>Before you open the first CV</h2>
      <ul>
        <li>
          <strong>Must-haves agreed with the hiring manager:</strong> three to five, each one
          something you can check on a CV.
        </li>
        <li>
          <strong>Nice-to-haves written down separately,</strong> so they break ties and never
          decide on their own.
        </li>
        <li>
          <strong>The bar:</strong> how many must-haves a candidate needs to move on.
        </li>
        <li>
          <strong>Practical limits:</strong> location and work mode, how long a notice period you
          can wait for, and the budget range.
        </li>
        <li>
          <strong>Who makes the final call,</strong> and by when.
        </li>
      </ul>

      <h2>On every CV</h2>
      <ul>
        <li>
          <strong>Relevant experience:</strong> years with the must-have skills, not total years of
          work.
        </li>
        <li>
          <strong>Skills shown in their work,</strong> not only listed in a skills section.
        </li>
        <li>
          <strong>Their own contribution:</strong> what they built, decided or owned, rather than
          what their team did.
        </li>
        <li>
          <strong>Results and scope:</strong> numbers, outcomes, the size of what they worked on.
        </li>
        <li>
          <strong>Progression:</strong> more responsibility over time, in whatever form it takes.
        </li>
        <li>
          <strong>Fit with the practical limits:</strong> location or willingness to relocate if the
          role needs presence, and notice period if the CV states it.
        </li>
      </ul>

      <h2>Red flags worth a question, not an automatic reject</h2>
      <ul>
        <li>
          <strong>Gaps between jobs.</strong> Ask. Study, health, family and layoffs are all common
          reasons, and none of them says anything about how well someone works.
        </li>
        <li>
          <strong>Several very short stints.</strong> Ask why. Contracts and company closures look
          the same on paper as quick exits.
        </li>
        <li>
          <strong>A skills list far longer than the experience behind it.</strong> Check the work
          history for where each skill was used.
        </li>
        <li>
          <strong>Descriptions copied from the job description.</strong> Look for specifics only
          someone who did the work would know.
        </li>
        <li>
          <strong>Dates that do not add up.</strong> Ask, since it may be a typo.
        </li>
      </ul>

      <h2>Things that should not decide</h2>
      <ul>
        <li>Photo, age, gender, marital status, religion, caste or home town.</li>
        <li>The name of a college or a previous employer, on its own.</li>
        <li>The CV&rsquo;s design or length.</li>
        <li>Minor typos, unless written communication is part of the job.</li>
      </ul>

      <h2>Keeping it fair and consistent</h2>
      <ul>
        <li>Use the same checklist for every CV of the opening.</li>
        <li>Write a one-line reason for every decision.</li>
        <li>Screen in batches, with breaks, so the 150th CV gets the same read as the first.</li>
        <li>At the end, re-check a few of the rejects.</li>
        <li>Ask a second person to look at borderline cases.</li>
      </ul>

      <h2>After screening</h2>
      <ul>
        <li>
          Move the shortlist to a phone screen with the same questions for everyone: see our{' '}
          <Link to={`${paths.guides}/phone-screening-questions-software-engineers`}>
            phone screening questions for software engineers
          </Link>
          .
        </li>
        <li>Send the people you did not shortlist a short, polite note.</li>
        <li>
          Keep candidates&rsquo; data only as long as you need it, and delete what you no longer
          need.
        </li>
      </ul>

      <h2>How HR Mitra applies this checklist</h2>
      <p>
        HR Mitra reads the requirements from your job description and marks each one required or
        preferred, for you to check. It then reads every CV in full against them and shows the lines
        from the CV behind each result. A missing required skill, or too little of the experience
        the role needs, can reject a candidate whatever the score, while a missing preferred one is
        only ever a note. You set the bar for each opening: candidates at or above it pass, those
        just under it come to you to review, and you can override any result. Candidate data is
        deleted automatically 180 days after upload.
      </p>
      <ScreenFigure screen={SCREENS.cvScreening} className="mt-6" />
      <p>
        See how <Link to={paths.aiResumeScreening}>AI resume screening</Link> works, or how to{' '}
        <Link to={`${paths.guides}/how-to-shortlist-resumes-fast`}>
          shortlist 200 resumes in a day
        </Link>{' '}
        by hand.
      </p>
    </>
  );
}
