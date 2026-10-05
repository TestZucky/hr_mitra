import { Link } from 'react-router';
import { ScreenFigure } from '@/features/marketing/components/ScreenFigure';
import { SCREENS } from '@/features/marketing/screens';
import { paths } from '@/routes/paths';

/**
 * What it says HR Mitra does is the product as built: the requirements read
 * from the job description and marked required or preferred, every CV read
 * in full against them with the lines from the CV behind each result, the
 * opening's bar with the review band just under it, and 100 CVs an upload.
 */
export function ScreenFresherResumes() {
  return (
    <>
      <p>
        A fresher&rsquo;s resume has no work history to judge, and campus drives bring in hundreds
        of CVs that look almost the same: the same degree, similar marks, the same list of
        languages. Screening them well means looking for different evidence, and deciding what that
        evidence is before you open the pile.
      </p>

      <h2>Decide what &ldquo;ready&rdquo; means for this role</h2>
      <p>
        Without experience to check, the must-haves become what a new joiner needs on day one to
        learn fast. Agree three or four with the hiring manager, for example:
      </p>
      <ul>
        <li>The core subject the role builds on, such as programming, accounting or sales.</li>
        <li>Evidence they have applied it, not only studied it.</li>
        <li>The practical limits: location, joining date, shifts if any.</li>
      </ul>
      <p>
        Write them down. A short list you apply to every CV is fairer and faster than a gut feeling
        that drifts as the day goes on.
      </p>

      <h2>What to look for on a fresher&rsquo;s CV</h2>
      <ul>
        <li>
          <strong>Projects with specifics.</strong> What they built, what tools they used, what it
          did, and what part was theirs. &ldquo;Built a library management system in Java with a
          MySQL database&rdquo; tells you more than &ldquo;proficient in Java&rdquo;.
        </li>
        <li>
          <strong>Internships and part-time work,</strong> of any kind. A sales internship, a family
          business, tutoring or a college event they ran all show they can turn up and deliver.
        </li>
        <li>
          <strong>Links you can check:</strong> a GitHub profile with real commits, a portfolio, a
          published paper, a competition result.
        </li>
        <li>
          <strong>Certifications that took effort,</strong> where the role uses them. A proctored
          exam counts for more than a course completion badge.
        </li>
        <li>
          <strong>Clear writing,</strong> if the job involves writing to customers or colleagues.
        </li>
      </ul>

      <h2>What not to over-weigh</h2>
      <ul>
        <li>
          <strong>The college&rsquo;s name.</strong> Good candidates come from everywhere, and
          screening on the name narrows your pool without telling you about the person.
        </li>
        <li>
          <strong>Small differences in marks.</strong> 78% against 81% says little about how someone
          works. Use a minimum only if the role or a client truly needs one, and say so in the job
          description.
        </li>
        <li>
          <strong>Long skills lists.</strong> Freshers list everything they have touched. Look for
          the skills that show up again in their projects.
        </li>
        <li>
          <strong>CV design.</strong> A plain CV from a strong candidate is still a strong CV.
        </li>
      </ul>

      <h2>A fast, fair process for a campus pile</h2>
      <ol>
        <li>
          <strong>Knock-out pass:</strong> location, joining date and any hard requirement. This
          takes seconds a CV and clears out the clear misses.
        </li>
        <li>
          <strong>Evidence pass:</strong> for the rest, note which must-haves have evidence behind
          them, and where on the CV it is.
        </li>
        <li>
          <strong>Short call or test:</strong> for freshers, a 10-minute call about one project they
          built tells you more than the CV can. Ask what they would change if they did it again.
        </li>
        <li>
          <strong>Close the loop:</strong> tell everyone where they stand. Campus candidates talk to
          each other, and how you treat them shapes next year&rsquo;s drive.
        </li>
      </ol>
      <p>
        For more on keeping a big pile moving, see{' '}
        <Link to={`${paths.guides}/how-to-shortlist-resumes-fast`}>
          how to shortlist 200 resumes in a day
        </Link>
        .
      </p>

      <h2>Write the job description for freshers</h2>
      <p>
        If the description asks for &ldquo;1 to 2 years of experience&rdquo; and you hire freshers,
        you will screen out the people you want. Say &ldquo;freshers welcome&rdquo; or &ldquo;0 to 1
        years&rdquo;, and turn the must-haves into things a fresher can show: a project, an
        internship, a subject. Our guide on{' '}
        <Link to={`${paths.guides}/how-to-write-a-job-description`}>
          writing a job description that gets better CVs
        </Link>{' '}
        goes through it step by step.
      </p>

      <h2>How HR Mitra helps with a campus pile</h2>
      <p>
        HR Mitra reads the requirements from your job description and marks each one required or
        preferred, for you to check. Upload the CVs up to 100 at a time and every one is read in
        full against them, with the lines from the CV behind each result, so a project that shows
        the skill counts even when the skills section does not list it. You set the bar for the
        opening: candidates at or above it pass, those just under it come to you to review, and you
        can override any result.
      </p>
      <ScreenFigure screen={SCREENS.candidates} className="mt-6" />
      <p>
        See how <Link to={paths.bulkResumeScreening}>bulk resume screening</Link> works for
        high-volume hiring.
      </p>
    </>
  );
}
