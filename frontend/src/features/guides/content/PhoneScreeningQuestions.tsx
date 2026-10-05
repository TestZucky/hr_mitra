import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { ScreenFigure } from '@/features/marketing/components/ScreenFigure';
import { SCREENS } from '@/features/marketing/screens';
import { paths } from '@/routes/paths';

/**
 * Questions 1, 2, 8, 9 and 10 are the ones HR Mitra's own call asks
 * (`script.py`), and what it says about that call is the call as built: a
 * browser call of up to 10 minutes, every question in the same order, no
 * follow-ups of its own, recorded, transcribed and scored with reasons.
 */
function Question({
  number,
  question,
  strong,
  weak,
}: {
  number: number;
  question: string;
  strong: ReactNode;
  weak: ReactNode;
}) {
  return (
    <>
      <h3>
        {number}. &ldquo;{question}&rdquo;
      </h3>
      <ul>
        <li>
          <strong>Strong answer:</strong> {strong}
        </li>
        <li>
          <strong>Weak answer:</strong> {weak}
        </li>
      </ul>
    </>
  );
}

export function PhoneScreeningQuestions() {
  return (
    <>
      <p>
        A phone screen is a short call between the CV and the technical interview. Its job is
        narrow: confirm the CV holds up when the candidate talks about it, check the basics the role
        needs, and settle practical details like notice period and pay. Done well, the hiring
        manager only spends interview time on people who can do the job.
      </p>
      <p>
        You do not need to be an engineer to run a good one. Ask everyone the same questions, in the
        same order, and listen for specifics: names of things they built, problems they hit, what
        they did themselves.
      </p>

      <h2>How to structure a 15-minute call</h2>
      <ol>
        <li>Introduce yourself, the role, and check it is a good time: 1 minute.</li>
        <li>Their current role and most recent project: 3 to 4 minutes.</li>
        <li>Two or three technical questions that match the role and their CV: 5 to 6 minutes.</li>
        <li>Why they want a change, notice period and pay: 2 to 3 minutes.</li>
        <li>Their questions for you: 1 to 2 minutes.</li>
      </ol>

      <h2>Questions about their current work</h2>
      <Question
        number={1}
        question="Could you tell me briefly about your current role and what you work on day to day?"
        strong="names the product, their part in the team, the tools they use every day, and gives one concrete example."
        weak={'only a job title, or "we work on many things" with nothing they did themselves.'}
      />
      <Question
        number={2}
        question="Tell me about the most recent project you worked on, and what you did on it yourself."
        strong={
          'says "I", not only "we": what they designed, built or decided, and how it turned out.'
        }
        weak="describes the project in detail but never their own part in it."
      />

      <h2>Technical questions</h2>
      <p>Pick two or three that fit the role and what the CV claims.</p>
      <Question
        number={3}
        question="You mention [a technology] on your CV. What did you build with it, and what was hard about it?"
        strong="a specific feature, a problem they ran into, and how they solved it."
        weak="definitions that could come from the documentation, with no example of their own."
      />
      <Question
        number={4}
        question="Tell me about a bug in production you helped fix. How did you find the cause?"
        strong="the logs or metrics they checked, how they reproduced the problem, the root cause, and what they changed so it does not happen again."
        weak={'"we restarted the server", or blame without any detail.'}
      />
      <Question
        number={5}
        question="How do you test your code before it goes out?"
        strong="tests they write themselves, such as unit tests for the logic and some integration tests, a named tool (pytest, JUnit, Jest), code review, and tests running before a merge."
        weak={'"QA tests it", with nothing of their own.'}
      />
      <Question
        number={6}
        question="An API you own has become slow. What do you check first?"
        strong="measuring before changing anything: which endpoint is slow, which database query, whether an index or a cache is missing, and checking the fix with numbers."
        weak={'jumping to "add more servers", or a rewrite, without measuring first.'}
      />
      <Question
        number={7}
        question="A fix you deployed is failing in production. What do you do?"
        strong="limit the damage first by rolling back or switching the change off, tell the team, then find the root cause and add a test for it."
        weak="keeps patching the live system with no way back."
      />

      <h2>Motivation and practical details</h2>
      <Question
        number={8}
        question="Why are you looking for a change?"
        strong="clear reasons tied to the work: scope, technology, growth. Better pay is a fair reason too."
        weak="no reason at all, or only complaints about their current employer."
      />
      <h3>9. &ldquo;What is your notice period?&rdquo;</h3>
      <p>
        Note the exact number of days, and whether it can be shortened or bought out. Long notice
        periods are common in Indian tech companies, so it is worth knowing early whether this one
        fits your timeline.
      </p>
      <h3>10. &ldquo;What is your current CTC, and what are you expecting for this role?&rdquo;</h3>
      <p>
        Write down both numbers, and how much of the current figure is fixed if that matters for
        your budget. Do not negotiate on a phone screen: record it, and leave the offer to the
        hiring team.
      </p>

      <h2>Questions to avoid</h2>
      <p>
        Do not ask about age, marital status, plans for children, religion, caste, or health that
        has nothing to do with the job. None of it tells you whether someone can do the work, it
        invites bias into the decision, and it can lead to discrimination complaints.
      </p>

      <h2>How to score the call fairly</h2>
      <ul>
        <li>Ask every candidate the same questions in the same order.</li>
        <li>Write down what they said, not your impression of them.</li>
        <li>
          Rate each area, for example from 1 to 5, against what a strong answer looks like above.
        </li>
        <li>Decide after the call, not during it.</li>
        <li>If two people run screens, agree first on what a strong answer sounds like.</li>
      </ul>

      <h2>Screening every candidate without making every call</h2>
      <p>
        HR Mitra runs this call for you. When a candidate clears your bar on the resume screen, they
        are emailed a link and take the call in a browser on their phone or laptop, for up to 10
        minutes. Our AI interviewer asks about their current role and a recent piece of their work,
        four questions about the work written from your job description and their CV, why they want
        a change, their notice period and their current and expected CTC, every question in the same
        order for everyone. The call is recorded and transcribed, and you get a score with the
        reasons behind it.
      </p>
      <ScreenFigure screen={SCREENS.phoneScreen} className="mt-6" />
      <p>
        See how <Link to={paths.aiPhoneScreening}>AI phone screening</Link> works, or read our{' '}
        <Link to={`${paths.guides}/resume-screening-checklist`}>resume screening checklist</Link>{' '}
        for the step before the call.
      </p>
    </>
  );
}
