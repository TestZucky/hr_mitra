import { Link } from 'react-router';
import { paths } from '@/routes/paths';
import { LegalLayout, LegalSection } from './LegalLayout';

/** The agreement for using HR Mitra, short enough to actually be read. */
export function TermsPage() {
  return (
    <LegalLayout title="Terms of Service" intro="Last updated 28 September 2026.">
      <LegalSection title="The agreement">
        <p>
          These terms apply when you create an HR Mitra account or use the service. By signing up
          you agree to them and to our{' '}
          <Link to={paths.privacy} className="font-medium text-primary underline">
            Privacy Policy
          </Link>
          . If you use HR Mitra for a company, you confirm you may accept these terms for it.
        </p>
      </LegalSection>

      <LegalSection title="What HR Mitra does">
        <p>
          HR Mitra reads job descriptions and CVs, compares each CV with the job, recommends whether
          to take the candidate forward, writes pre-screen questions, and can hold a short recorded
          AI voice interview with a candidate. <strong>It assists; it does not decide.</strong> AI
          can be wrong, so check its recommendations before acting on them. Hiring decisions, and
          their consequences, are yours.
        </p>
      </LegalSection>

      <LegalSection title="Your account">
        <ul>
          <li>Give accurate details and keep your password to yourself.</li>
          <li>You are responsible for what happens under your account.</li>
          <li>Tell us straight away if you think someone else has used it.</li>
        </ul>
      </LegalSection>

      <LegalSection title="Candidate data you upload">
        <p>When you upload CVs or send interview links, you confirm that:</p>
        <ul>
          <li>you obtained the CVs lawfully, for a real opening, and may use them for hiring;</li>
          <li>candidates know their data may be screened with the help of AI;</li>
          <li>
            you will use the results only for hiring, and never to discriminate on grounds such as
            gender, religion, caste, age, disability or marital status.
          </li>
        </ul>
        <p>
          You remain responsible for that data as the party collecting it. We process it only to
          provide the service, as described in the Privacy Policy.
        </p>
      </LegalSection>

      <LegalSection title="Fair use">
        <p>Do not:</p>
        <ul>
          <li>upload anything unlawful, or data you have no right to use;</li>
          <li>try to break, overload, probe or reverse-engineer the service;</li>
          <li>get around the free plan&apos;s limits, for example with extra accounts;</li>
          <li>resell the service without our written agreement.</li>
        </ul>
        <p>We may suspend an account that breaks these rules, and will tell you why.</p>
      </LegalSection>

      <LegalSection title="Plans and payment">
        <p>
          The free plan and paid options are described on our pricing section. Prices are in Indian
          rupees and may change; a change never applies to something you have already paid for. Paid
          plans are one-off purchases that never renew by themselves, and are refunded as our{' '}
          <Link to={paths.refunds} className="font-medium text-primary underline">
            Refund and Cancellation Policy
          </Link>{' '}
          says.
        </p>
      </LegalSection>

      <LegalSection title="Your content">
        <p>
          Your job descriptions, candidate data and decisions stay yours. You give us permission to
          process them only to run HR Mitra for you. The HR Mitra software, brand and design are
          ours.
        </p>
      </LegalSection>

      <LegalSection title="Availability and liability">
        <p>
          We work to keep HR Mitra available and correct, but provide it &ldquo;as is&rdquo;,
          without a guarantee that it will be uninterrupted or error-free. To the extent the law
          allows, we are not liable for indirect losses, lost profits, or hiring decisions made
          using the service, and our total liability is limited to what you paid us in the three
          months before the claim.
        </p>
      </LegalSection>

      <LegalSection title="Ending the agreement">
        <p>
          You can stop using HR Mitra at any time and ask us to delete your account. We may end the
          service with 30 days&apos; notice, or straight away for a serious breach of these terms.
        </p>
      </LegalSection>

      <LegalSection title="Changes and law">
        <p>
          We will tell you before material changes to these terms take effect. These terms are
          governed by the laws of India.
        </p>
      </LegalSection>

      <LegalSection title="Questions and complaints">
        <p>
          Write to us through the{' '}
          <Link to={paths.contact} className="font-medium text-primary underline">
            contact page
          </Link>
          . Complaints are read by a person and answered within 30 days.
        </p>
      </LegalSection>
    </LegalLayout>
  );
}
