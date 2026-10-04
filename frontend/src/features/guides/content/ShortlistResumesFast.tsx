import { Link } from 'react-router';
import { ScreenFigure } from '@/features/marketing/components/ScreenFigure';
import { SCREENS } from '@/features/marketing/screens';
import { paths } from '@/routes/paths';

/**
 * Every number here is arithmetic shown in the text, from the times it states
 * (5 to 7 minutes for a careful read, the figure `timeModel.ts` uses), never a
 * statistic about the market. What it says HR Mitra does is the product as
 * built: the opening's bar and review band, quotes from the CV, 100 CVs an
 * upload, PDF or .docx.
 */
export function ShortlistResumesFast() {
  return (
    <>
      <p>
        A popular opening can bring in a couple of hundred CVs. Read carefully, at five to seven
        minutes each, 200 resumes are 17 to 23 hours of reading: two to three working days before
        anyone has been called.
      </p>
      <p>
        The method below gets you to a fair shortlist in about one day. It works because you decide
        what matters before you open a single CV, and because you only spend real time on CVs that
        can still make the list.
      </p>

      <h2>Step 1: Write down the must-haves first (about 30 minutes)</h2>
      <p>Sit with the job description, ideally with the hiring manager, and split it in two.</p>
      <ul>
        <li>
          <strong>Must-haves:</strong> three to five things nobody can do this job without. For a
          backend developer that might be &ldquo;3 or more years building APIs in Python&rdquo;,
          &ldquo;has worked with PostgreSQL&rdquo; and &ldquo;can work from Pune two days a
          week&rdquo;.
        </li>
        <li>
          <strong>Nice-to-haves:</strong> everything else. They break ties later; they never decide
          whether a CV moves on.
        </li>
      </ul>
      <p>
        Make every must-have something you can check on a CV. &ldquo;Strong communication&rdquo;
        cannot be read from a resume, so it belongs in the phone screen, not here. Then agree the
        bar: how many must-haves a candidate needs to move on.
      </p>

      <h2>Step 2: Run a knock-out pass (about 30 seconds a CV)</h2>
      <p>
        Read each CV only for the must-haves that are yes or no: years with the core skill, location
        or willingness to relocate, a required certification. Put every CV in one of three piles:{' '}
        <strong>Yes</strong>, <strong>Maybe</strong> or <strong>No</strong>. Do not score anything
        yet.
      </p>
      <p>
        At 30 seconds a CV, 200 CVs take about 100 minutes. A CV that clearly misses a must-have
        leaves here, and never costs you more than half a minute.
      </p>

      <h2>Step 3: Score the Yes pile with evidence (about 4 minutes a CV)</h2>
      <p>Now read properly. For each must-have, give a score:</p>
      <ul>
        <li>
          <strong>0</strong>: no sign of it.
        </li>
        <li>
          <strong>1</strong>: mentioned, for example in a skills list.
        </li>
        <li>
          <strong>2</strong>: shown in their work: a project, a result, how long they did it.
        </li>
      </ul>
      <p>
        Write one line of evidence next to each score, copied from the CV. &ldquo;Built the payments
        API in FastAPI and owned it for two years&rdquo; is a 2. &ldquo;Skills: Python,
        FastAPI&rdquo; is a 1. Look for what the candidate did themselves (&ldquo;I designed&rdquo;)
        rather than what their team did (&ldquo;worked on&rdquo;).
      </p>

      <h2>Step 4: Give the Maybe pile one quick look (about 2 minutes a CV)</h2>
      <p>
        Maybes are often CVs that say the right thing in other words: &ldquo;Postgres&rdquo; for
        PostgreSQL, &ldquo;Django REST Framework&rdquo; for building APIs. Read each one once
        against your bar and move it to Yes or No. Do not let it become a second Yes pile.
      </p>

      <h2>How the day adds up</h2>
      <p>Your piles will be different sizes, but as an example, with 60 Yes and 40 Maybe:</p>
      <ul>
        <li>Must-haves written down: 30 minutes</li>
        <li>Knock-out pass, 200 CVs at 30 seconds: 1 hour 40 minutes</li>
        <li>Scoring, 60 CVs at 4 minutes: 4 hours</li>
        <li>Maybe pile, 40 CVs at 2 minutes: 1 hour 20 minutes</li>
        <li>
          <strong>Total: about 7 hours 30 minutes</strong>
        </li>
      </ul>
      <p>
        Most of the time goes on the CVs that can still make the shortlist, which is where it should
        go.
      </p>

      <h2>Step 5: Phone screen the top of the list</h2>
      <p>
        Take the highest scores to a short phone screen, with the same questions in the same order
        for everyone. Our guide to{' '}
        <Link to={`${paths.guides}/phone-screening-questions-software-engineers`}>
          phone screening questions for software engineers
        </Link>{' '}
        has the questions and what good answers sound like.
      </p>

      <h2>Mistakes that cost the most time</h2>
      <ul>
        <li>
          <strong>Matching keywords instead of reading.</strong> People describe the same skill in
          different words. A keyword search misses some of them and rewards CVs stuffed with terms.
        </li>
        <li>
          <strong>Letting the bar drift.</strong> The 150th CV gets read differently from the fifth
          when you are tired. Score against the written must-haves, take breaks, and re-check a few
          early decisions at the end.
        </li>
        <li>
          <strong>Weighing college or company names.</strong> They say little about whether someone
          can do this job. Look at what they did.
        </li>
        <li>
          <strong>Skipping late applicants.</strong> The last CV in the inbox deserves the same read
          as the first.
        </li>
        <li>
          <strong>Deciding without writing down why.</strong> A one-line reason per decision makes
          the shortlist easy to explain to the hiring manager, and easy to revisit.
        </li>
      </ul>

      <h2>Where AI screening fits</h2>
      <p>
        Steps 2 to 4 are the slow part: reading every CV against the same must-haves. That is the
        part HR Mitra does. It reads the requirements from your job description, reads each CV in
        full against them, and shows the lines from the CV behind every score. Candidates at or
        above your bar pass, those just below it come to you to review, and the rest are rejected,
        and you can override any result. You upload up to 100 CVs at a time, as PDF or Word files.
      </p>
      <ScreenFigure screen={SCREENS.candidates} className="mt-6" />
      <p>
        See how <Link to={paths.aiResumeScreening}>AI resume screening</Link> and{' '}
        <Link to={paths.bulkResumeScreening}>bulk resume screening</Link> work.
      </p>
    </>
  );
}
