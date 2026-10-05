import { Link } from 'react-router';
import { ScreenFigure } from '@/features/marketing/components/ScreenFigure';
import { SCREENS } from '@/features/marketing/screens';
import { paths } from '@/routes/paths';

/**
 * What it says HR Mitra does is the product as built: the job description
 * uploaded as a PDF or Word file, the requirements read out of it (skills,
 * years of experience, location, certifications) and marked required or
 * preferred for the HR to check, and a missing required one able to reject
 * while a missing preferred one never does.
 */
export function WriteJobDescription() {
  return (
    <>
      <p>
        Most screening problems start before the first CV arrives. A job description that lists
        fifteen &ldquo;requirements&rdquo;, half of them wishes, brings in hundreds of CVs that
        match none of them well, and leaves you deciding what the role really needs while you
        screen. A clear one does the opposite: fewer, better applications, and a screen that almost
        runs itself.
      </p>

      <h2>Start with the work, not the title</h2>
      <p>
        Titles mean different things at different companies. A &ldquo;Senior Executive&rdquo; can be
        a fresher&rsquo;s first promotion or a team lead. Before you write anything, ask the hiring
        manager three questions:
      </p>
      <ul>
        <li>What will this person spend most of their week doing?</li>
        <li>What should they have delivered by the end of their first six months?</li>
        <li>What has gone wrong with people in this role before?</li>
      </ul>
      <p>
        The answers give you the opening paragraph of the description and, more importantly, the
        real must-haves.
      </p>

      <h2>Separate must-haves from nice-to-haves</h2>
      <p>
        This is the single change that improves CV quality most. Keep the must-haves to three to
        five, and make each one something you can check on a CV:
      </p>
      <ul>
        <li>
          <strong>Checkable:</strong> &ldquo;2+ years building REST APIs in Java&rdquo;, not
          &ldquo;strong backend skills&rdquo;.
        </li>
        <li>
          <strong>Truly required:</strong> would you reject an otherwise great candidate without it?
          If not, it is a nice-to-have.
        </li>
        <li>
          <strong>About ability, not background:</strong> the skill a degree is meant to prove,
          rather than the degree itself, unless the role legally needs it.
        </li>
      </ul>
      <p>
        Put the nice-to-haves in their own list, clearly labelled. Candidates who meet the
        must-haves but only some of the extras will still apply, and they are often the best hires.
      </p>

      <h2>Be specific about experience</h2>
      <p>
        &ldquo;3 to 5 years&rdquo; of what? Total years of work tell you little. Write the years
        against the skill: &ldquo;at least 2 years of B2B inside sales&rdquo; or &ldquo;1 year
        handling payroll for 200+ employees&rdquo;. It saves you from reading CVs with eight years
        of unrelated work, and it tells a strong candidate with four focused years that they
        qualify.
      </p>

      <h2>State the practical details</h2>
      <p>
        Candidates in India filter on these before anything else, and leaving them out fills your
        pile with people who will drop out at the offer stage:
      </p>
      <ul>
        <li>
          <strong>Location and work mode:</strong> the city, and whether the role is on-site, hybrid
          or remote.
        </li>
        <li>
          <strong>Notice period:</strong> how long you can wait, if it matters. &ldquo;Immediate
          joiners preferred&rdquo; is fine when it is true.
        </li>
        <li>
          <strong>Salary range:</strong> even a broad band cuts out the applications that were never
          going to work.
        </li>
        <li>
          <strong>Shifts or travel,</strong> if the role has them.
        </li>
      </ul>

      <h2>Cut what does not help</h2>
      <ul>
        <li>
          <strong>Generic traits:</strong> &ldquo;team player&rdquo;, &ldquo;self-starter&rdquo; and
          &ldquo;excellent communication skills&rdquo; are in every description and on every CV. Say
          what the communication is: &ldquo;explains delays to clients over the phone&rdquo;.
        </li>
        <li>
          <strong>Long lists of tools.</strong> If someone knows two of the five, will they learn
          the rest in a month? Then list the two.
        </li>
        <li>
          <strong>Words that put people off for no reason:</strong> &ldquo;young&rdquo;,
          &ldquo;rockstar&rdquo;, a gender, an age limit or a specific college.
        </li>
      </ul>

      <h2>A simple structure</h2>
      <ol>
        <li>
          <strong>About the role,</strong> two or three sentences on what the person will do and why
          it matters.
        </li>
        <li>
          <strong>What you will do,</strong> four to six bullet points.
        </li>
        <li>
          <strong>Must-haves,</strong> three to five, checkable.
        </li>
        <li>
          <strong>Nice-to-haves,</strong> labelled as such.
        </li>
        <li>
          <strong>Practical details:</strong> location, work mode, notice period, salary range.
        </li>
        <li>
          <strong>How to apply</strong> and what happens next.
        </li>
      </ol>

      <h2>Use the same list to screen</h2>
      <p>
        The must-haves you wrote are your screening checklist. Check every CV against them, in the
        same order, and the nice-to-haves only break ties. Our{' '}
        <Link to={`${paths.guides}/resume-screening-checklist`}>resume screening checklist</Link>{' '}
        covers the rest.
      </p>

      <h2>How HR Mitra uses your job description</h2>
      <p>
        When you add an opening, you upload the job description as a PDF or Word file, or paste it.
        HR Mitra fills in the opening from it, the title, location, salary, experience and notice
        period, and reads out what the role needs: skills, years of experience, location and
        certifications, each marked required or preferred, for you to check before any CV is
        screened. A CV missing a required one can be rejected whatever its score, and a missing
        preferred one is only ever a note. A description with a clear must-have list gives you a
        sharper shortlist.
      </p>
      <ScreenFigure screen={SCREENS.cvScreening} className="mt-6" />
      <p>
        See how <Link to={paths.aiResumeScreening}>AI resume screening</Link> reads every CV against
        those requirements.
      </p>
    </>
  );
}
