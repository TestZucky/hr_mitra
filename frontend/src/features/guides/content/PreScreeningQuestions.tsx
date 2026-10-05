import { Link } from 'react-router';
import { ScreenFigure } from '@/features/marketing/components/ScreenFigure';
import { SCREENS } from '@/features/marketing/screens';
import { paths } from '@/routes/paths';

/**
 * What it says HR Mitra does is the product as built, word for word with the
 * AI phone screening page (`useCases.ts`): a link that stays open 10 days, a
 * browser call of at most 10 minutes, the current role and a recent piece
 * of work, four questions about the work from the job description and CV,
 * why they want a change, notice period, current and expected CTC, every
 * question to every candidate in the same order, recorded, transcribed and
 * scored.
 */
export function PreScreeningQuestions() {
  return (
    <>
      <p>
        A good CV can still be the wrong candidate: a three-month notice period for a role that
        starts in two weeks, an expected CTC far above the budget, or no wish to move to the city. A
        short pre-screen finds these out before anyone spends an hour on an interview. The trick is
        to ask the same questions of everyone, in the same order, and write down the answers.
      </p>

      <h2>The practical questions</h2>
      <p>These settle whether an offer could work at all. Ask them early.</p>
      <ol>
        <li>
          <strong>
            &ldquo;What is your notice period, and is any of it negotiable or already served?&rdquo;
          </strong>{' '}
          In India, 30, 60 and 90 days are all common, and some candidates can buy out part of it.
          Know your limit before you ask.
        </li>
        <li>
          <strong>&ldquo;What is your current CTC, and what are you expecting?&rdquo;</strong> Ask
          for both, and whether the current figure includes variable pay. If the expectation is far
          above the range, say so now rather than at the offer.
        </li>
        <li>
          <strong>&ldquo;Are you comfortable with the location and work mode?&rdquo;</strong> Name
          the city and the days in office. For a move, ask about the timing.
        </li>
        <li>
          <strong>&ldquo;Do you have other offers or interviews in progress?&rdquo;</strong> Not to
          pressure anyone, but to know your timeline.
        </li>
        <li>
          <strong>
            &ldquo;Is there anything about the role, as described, that does not suit you?&rdquo;
          </strong>{' '}
          Shifts, travel, targets. It is better to hear it now.
        </li>
      </ol>

      <h2>The motivation questions</h2>
      <ol start={6}>
        <li>
          <strong>&ldquo;Why are you looking for a change?&rdquo;</strong> Listen for what they want
          more of, not only what they want to leave. If the answer is something this role will not
          give them either, the hire will not last.
        </li>
        <li>
          <strong>&ldquo;What do you know about this role, and what made you apply?&rdquo;</strong>{' '}
          A candidate who read the description is a candidate who wants this job, not any job.
        </li>
      </ol>

      <h2>The experience questions</h2>
      <p>
        The practical answers say whether a hire could happen. These say whether it should. Keep
        them to the must-haves on your list.
      </p>
      <ol start={8}>
        <li>
          <strong>
            &ldquo;Walk me through your current role. What does a normal week look like?&rdquo;
          </strong>{' '}
          It shows what they actually do, which is often different from the title.
        </li>
        <li>
          <strong>
            &ldquo;Tell me about your most recent project. What part was yours?&rdquo;
          </strong>{' '}
          Push gently for &ldquo;I&rdquo; rather than &ldquo;we&rdquo;.
        </li>
        <li>
          <strong>One question per must-have skill,</strong> asking how they used it and what went
          wrong. For engineering roles, our{' '}
          <Link to={`${paths.guides}/phone-screening-questions-software-engineers`}>
            phone screening questions for software engineers
          </Link>{' '}
          has ten ready to use.
        </li>
      </ol>

      <h2>Questions to keep out</h2>
      <p>
        Do not ask about age, marital status, plans for children, religion, caste, health or family
        background. None of it tells you whether someone can do the job, and it opens the door to
        unfair decisions, whether or not anyone meant them.
      </p>

      <h2>Make it consistent</h2>
      <ul>
        <li>Ask every candidate the same questions, in the same order.</li>
        <li>Write the answers down as you go, in a fixed format, so you can compare them.</li>
        <li>Decide what a pass looks like before the first call, not after the tenth.</li>
        <li>Keep it to 10 to 15 minutes. A pre-screen is a filter, not the interview.</li>
      </ul>

      <h2>How HR Mitra runs the pre-screen for you</h2>
      <p>
        Candidates who pass the resume screen are emailed a link to an AI phone screen, which stays
        open for 10 days. They take the call in a browser on their phone or laptop, for up to 10
        minutes. The AI asks about their current role and a recent piece of their work, four
        questions about the work written from your job description and their CV, why they want a
        change, their notice period, and their current and expected CTC. Every candidate is asked
        every question, in the same order. You get the recording, the transcript and a score with
        its reasons, and you decide who moves on.
      </p>
      <ScreenFigure screen={SCREENS.phoneScreen} className="mt-6" />
      <p>
        See how <Link to={paths.aiPhoneScreening}>AI phone screening</Link> works.
      </p>
    </>
  );
}
