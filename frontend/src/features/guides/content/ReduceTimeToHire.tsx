import { Link } from 'react-router';
import { ScreenFigure } from '@/features/marketing/components/ScreenFigure';
import { SCREENS } from '@/features/marketing/screens';
import { funnel, totalMinutes } from '@/features/marketing/timeModel';
import { paths } from '@/routes/paths';

const SAMPLE = 100;
const stages = funnel(SAMPLE);
const hours = (minutes: number) => `${Math.floor(minutes / 60)}h ${minutes % 60}m`;

/**
 * The time numbers are the front page's model (`timeModel.ts`): 6 minutes a
 * CV, a 10-minute call for one CV in ten, and the HR's own minutes with HR
 * Mitra. What it says HR Mitra does is the product as built: CVs screened
 * within minutes of upload, the AI phone screen link sent by itself to
 * candidates who pass, open 10 days.
 */
export function ReduceTimeToHire() {
  return (
    <>
      <p>
        Time to hire is the number of days from a candidate applying to accepting an offer. Most of
        those days are not spent interviewing. They are spent waiting: for someone to open the pile
        of CVs, for a free slot to call people back, for feedback after a round. The screening stage
        is where most of that waiting happens, and where it is easiest to cut.
      </p>

      <h2>Why screening is slow</h2>
      <p>
        Take one opening with {SAMPLE} CVs. Reading each one carefully takes about 6 minutes, so
        reading alone is 10 hours. Then the best tenth, 10 candidates, need a phone screen of about
        10 minutes each, plus the time to reach them. With the decisions on top, that comes to about{' '}
        {hours(totalMinutes(stages, 'manual'))} of work for one role, before the first real
        interview. Spread across a week of other tasks, it easily becomes two.
      </p>
      <p>
        Meanwhile, the strongest candidates are interviewing elsewhere. A good candidate who applied
        on Monday and hears back the following Friday may already have an offer.
      </p>

      <h2>Where the days go, and how to win them back</h2>

      <h3>1. Agree the must-haves before the job goes live</h3>
      <p>
        Every round of &ldquo;actually, we also need&rdquo; after screening starts sends you back
        through the pile. Settle three to five checkable must-haves with the hiring manager first.
        Our guide on{' '}
        <Link to={`${paths.guides}/how-to-write-a-job-description`}>
          writing a job description that gets better CVs
        </Link>{' '}
        shows how.
      </p>

      <h3>2. Screen in daily batches, not one big pile</h3>
      <p>
        Waiting for applications to close and then screening everything at once guarantees that the
        earliest applicants wait longest. Screen what came in each day, so a strong candidate hears
        from you within a day or two.
      </p>

      <h3>3. Use a knock-out pass</h3>
      <p>
        Location, notice period and the one or two hard requirements can be checked in seconds. Do
        that first, and spend the careful reading only on the CVs that could work. The full method
        is in{' '}
        <Link to={`${paths.guides}/how-to-shortlist-resumes-fast`}>
          how to shortlist 200 resumes in a day
        </Link>
        .
      </p>

      <h3>4. Stop chasing phone screens</h3>
      <p>
        Scheduling is the slowest part of phone screening: missed calls, call-backs, candidates who
        can only talk after work. Offer candidates a way to do the first screen when it suits them,
        or block fixed calling hours and send slots rather than calling cold. Keep the questions the
        same for everyone; our{' '}
        <Link to={`${paths.guides}/pre-screening-questions`}>pre-screening questions</Link> are a
        good start.
      </p>

      <h3>5. Book interview slots before you need them</h3>
      <p>
        Ask the hiring manager for two or three fixed interview slots a week while the job is open.
        When a candidate clears the screen, offer one of those slots the same day, instead of
        starting a new round of calendar messages.
      </p>

      <h3>6. Decide in a day</h3>
      <p>
        Agree with the hiring manager that feedback after each round comes within one working day. A
        written scorecard against the must-haves makes that quick: the decision is mostly made by
        the time the interview ends.
      </p>

      <h2>Measure it</h2>
      <p>
        Track two dates for every hire: when they applied and when they accepted. Then look at where
        the gaps are longest. If most of the time sits between applying and the first call,
        screening is your bottleneck, and the steps above will help most.
      </p>

      <h2>How HR Mitra shortens the screening stage</h2>
      <p>
        HR Mitra screens a batch of CVs within minutes of upload, and candidates who pass get an AI
        phone screen link by themselves, which stays open for 10 days. They take the call when it
        suits them, and you get the result without scheduling anything. For the same {SAMPLE} CVs,
        your own time comes to about {totalMinutes(stages, 'mitra')} minutes, against about{' '}
        {hours(totalMinutes(stages, 'manual'))} by hand.
      </p>
      <ScreenFigure screen={SCREENS.overview} className="mt-6" />
      <p>
        See how <Link to={paths.bulkResumeScreening}>bulk resume screening</Link> and{' '}
        <Link to={paths.aiPhoneScreening}>AI phone screening</Link> work together.
      </p>
    </>
  );
}
