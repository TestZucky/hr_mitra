import { Link } from 'react-router';
import { paths } from '@/routes/paths';
import { LegalLayout, LegalSection } from './LegalLayout';

/**
 * What HR Mitra keeps, why, who else sees it, and for how long, in plain
 * words. The facts here are the product's own: the 180-day candidate
 * retention is `RETENTION_DAYS`, and the processors are the ones configured.
 */
export function PrivacyPage() {
  return (
    <LegalLayout title="Privacy Policy" intro="Last updated 4 October 2026.">
      <LegalSection title="Who we are">
        <p>
          HR Mitra is a hiring assistant for HR professionals and recruiters. It reads job
          descriptions and CVs, screens candidates against the job, and can hold a short AI voice
          interview with a shortlisted candidate. This policy explains what personal data we handle
          when you use HR Mitra, and what we do with it. We follow India&apos;s Digital Personal
          Data Protection Act, 2023.
        </p>
      </LegalSection>

      <LegalSection title="Two kinds of people, two roles">
        <ul>
          <li>
            <strong>HR users</strong> (you, if you have an account). For your account data we decide
            what is collected and why.
          </li>
          <li>
            <strong>Candidates</strong> whose CVs an HR user uploads. The HR user decides to collect
            and screen that data; HR Mitra processes it on their behalf and only for that purpose.
            If you are a candidate, the hiring team you applied to is your first point of contact,
            and you can also write to us.
          </li>
        </ul>
      </LegalSection>

      <LegalSection title="What we collect">
        <ul>
          <li>
            <strong>Account:</strong> your name, email address, company name (optional) and a
            securely hashed password. We never store your password itself.
          </li>
          <li>
            <strong>Your work:</strong> the openings you create, job descriptions you paste or
            upload, and your decisions on candidates.
          </li>
          <li>
            <strong>Candidate data:</strong> CV files and what is read from them (name, contact
            details, experience, skills, education), screening results, pre-screen questions, and,
            for the voice interview, the call recording, transcript and assessment, and three small
            camera photos per call (the interview needs the camera). Photos are only shown to the
            hiring team; no face recognition is run on them.
          </li>
          <li>
            <strong>Feedback:</strong> reports, ratings and messages you send us, with the page you
            sent them from.
          </li>
          <li>
            <strong>Technical data:</strong> IP address, sign-in times and a record of
            security-relevant actions (such as downloading a CV), kept to protect your account.
          </li>
        </ul>
        <p>
          We use one essential cookie, to keep you signed in. We do not use advertising or tracking
          cookies, and we do not sell personal data.
        </p>
      </LegalSection>

      <LegalSection title="Why we use it">
        <ul>
          <li>To run the service: screening CVs, writing questions, holding interviews.</li>
          <li>
            To keep accounts secure: sign-in codes, lockouts after failed attempts, audit logs.
          </li>
          <li>
            To send the emails the service needs: confirmation codes, interview links, results.
          </li>
          <li>To fix problems and improve the product, using the reports and ratings you send.</li>
        </ul>
        <p>
          The AI gives a recommendation. The hiring decision is always made by the HR user, who can
          override it.
        </p>
      </LegalSection>

      <LegalSection title="Who else handles it">
        <p>We use a small number of service providers, each only for its part of the job:</p>
        <ul>
          <li>
            <strong>OpenAI</strong>, to read job descriptions and CVs, screen them, and run and
            transcribe the voice interview. Data sent through its API is not used to train its
            models.
          </li>
          <li>
            <strong>Google Cloud</strong>, where the application, database and files are hosted.
          </li>
          <li>
            <strong>Resend</strong>, to deliver emails.
          </li>
          <li>
            <strong>Sentry</strong>, to report application errors. Error reports are scrubbed of
            personal data before they leave our servers.
          </li>
          <li>
            <strong>Cloudflare</strong>, for the bot check on sign-up and password reset, and to
            count visits to our public pages (Cloudflare Web Analytics). Visits are counted without
            cookies and without identifying you, and never on the signed-in app or a
            candidate&rsquo;s interview page.
          </li>
        </ul>
        <p>
          Some of these providers may process data outside India. We share data only as needed to
          provide the service, or when the law requires it.
        </p>
      </LegalSection>

      <LegalSection title="How long we keep it">
        <ul>
          <li>
            <strong>Candidate data</strong> is forgotten 180 days after upload: the CV file, the
            details read from it, the quotes used as evidence and any interview recording and photos
            are deleted. An HR user can also erase a candidate at any time.
          </li>
          <li>
            <strong>Your account</strong> is kept while it is open. When it is deleted, your
            openings, candidates and feedback go with it.
          </li>
          <li>
            <strong>Free plan usage</strong> is kept after an account is deleted: how many CVs,
            openings and AI phone screens were used, against a one-way hash of your email address,
            never the address itself. It exists only so the free plan cannot be claimed again by
            signing up afresh.
          </li>
          <li>
            <strong>Security records</strong> are kept for as long as they are needed to protect
            accounts, and contain no candidate data.
          </li>
        </ul>
      </LegalSection>

      <LegalSection title="Your rights">
        <p>
          You can ask to see, correct or delete your personal data, withdraw consent, or raise a
          complaint. You can change your name and company on your profile at any time. For anything
          else, including requests from candidates, use our{' '}
          <Link
            to={`${paths.contact}?topic=PRIVACY`}
            className="font-medium text-primary underline"
          >
            contact page
          </Link>
          . We reply within 30 days. If you are not satisfied, you may complain to the Data
          Protection Board of India.
        </p>
      </LegalSection>

      <LegalSection title="Security">
        <p>
          Data is encrypted in transit and at rest. Files are kept in private storage, candidate
          data is visible only to the HR user who uploaded it, and our own team looks at it only to
          fix a problem you have reported.
        </p>
      </LegalSection>

      <LegalSection title="Changes">
        <p>
          If we change this policy in a way that matters, we will tell you by email or in the app
          before the change takes effect.
        </p>
      </LegalSection>
    </LegalLayout>
  );
}
