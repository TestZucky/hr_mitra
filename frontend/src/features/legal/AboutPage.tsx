import { Link } from 'react-router';
import { CtaButton } from '@/features/marketing/components/CtaButton';
import { CV_PRICE_RUPEES, FREE_PLAN } from '@/features/plan/payAsYouScan';
import { paths } from '@/routes/paths';
import { LegalLayout, LegalSection } from './LegalLayout';

/**
 * Who is behind the product and what it stands for, in the policies' layout.
 * Signed "the HR Mitra team" by choice (2026-10-04): no names. Every claim is
 * the product as built: the bar and its review band, quotes as evidence, the
 * same questions on every call, 180-day deletion, the price list.
 */
export function AboutPage() {
  return (
    <LegalLayout
      title="About HR Mitra"
      intro="An AI hiring assistant for HR teams, built so that every CV gets read and every decision stays with you."
    >
      <LegalSection title="What HR Mitra does">
        <p>
          HR Mitra reads every CV against your job description, ranks who fits with the reasons
          behind each result, and runs a short AI phone screen with the candidates who clear your
          bar. You see the evidence and make every hiring decision.
        </p>
      </LegalSection>

      <LegalSection title="Why we built it">
        <p>
          A single opening can bring in hundreds of CVs. Reading each one carefully takes several
          minutes, so in practice the pile gets skimmed. CVs near the bottom are never properly
          read, the bar drifts as the day goes on, and good candidates are missed because they
          described their work in different words from the job description. Then come the phone
          screens, one call at a time.
        </p>
        <p>
          We built HR Mitra so that every CV gets a full, consistent read against the same
          requirements, and every shortlisted candidate gets the same first conversation, while the
          decisions stay with the people who make them.
        </p>
      </LegalSection>

      <LegalSection title="What we believe">
        <ul>
          <li>
            <strong>The AI recommends, you decide.</strong> Candidates just under your bar come to
            you to review, and you can override any result, including an AI reject.
          </li>
          <li>
            <strong>Every result shows its reasons.</strong> Each score comes with the lines from
            the CV behind it, so you can check a verdict in seconds instead of trusting a number.
          </li>
          <li>
            <strong>Every candidate gets the same chance.</strong> Every CV is read in full against
            the same requirements, and every AI phone screen asks the same kinds of questions in the
            same order.
          </li>
          <li>
            <strong>You pay for what you use.</strong> Start free with {FREE_PLAN.cvs} CVs. Pay As
            You Scan, coming soon, is &#8377;{CV_PRICE_RUPEES} a CV, with credits that never expire.
          </li>
        </ul>
      </LegalSection>

      <LegalSection title="Candidate data">
        <p>
          Candidates trust you with their CVs, and you trust us with them. Candidate data is deleted
          automatically 180 days after upload. We never sell data, and OpenAI, which runs our AI,
          does not train on data sent through its API. The details are in our{' '}
          <Link to={paths.privacy} className="font-medium text-primary underline">
            privacy policy
          </Link>
          .
        </p>
      </LegalSection>

      <LegalSection title="Built for HR teams in India">
        <p>
          Prices are in rupees. Every AI phone screen asks the questions Indian hiring turns on,
          such as notice period and current and expected CTC. CVs work from anywhere you collect
          them, Naukri, LinkedIn or your inbox, as PDF or Word files.
        </p>
      </LegalSection>

      <LegalSection title="Talk to us">
        <p>
          Questions, ideas, or something not working?{' '}
          <Link to={paths.contact} className="font-medium text-primary underline">
            Write to us
          </Link>
          . Every message is read by a person.
        </p>
        <div className="pt-3">
          <CtaButton />
        </div>
      </LegalSection>
    </LegalLayout>
  );
}
