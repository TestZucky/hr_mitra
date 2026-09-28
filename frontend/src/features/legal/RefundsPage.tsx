import { Link } from 'react-router';
import { paths } from '@/routes/paths';
import { LegalLayout, LegalSection } from './LegalLayout';

/**
 * When a paid plan can be cancelled or refunded, written for the HR who
 * bought one. Required before a payment provider will take payments for us,
 * and linked from the footer, the pricing section and the terms.
 *
 * **The rules are the owner's to confirm** (drafted 2026-09-28): unused within
 * seven days, a charge with no plan, a double charge, and our own failure are
 * refunded; a plan that was used or has ended is not.
 */
export function RefundsPage() {
  return (
    <LegalLayout
      title="Refund and Cancellation Policy"
      intro="Last updated 28 September 2026. Paid plans are not on sale yet; this applies to them once they are."
    >
      <LegalSection title="What you buy">
        <p>
          The Free plan costs nothing. The paid plans, Weekly (7 days) and the 1-Day Boost (24
          hours), are <strong>one-off, prepaid purchases</strong>. They never renew by themselves
          and we never charge you again without you buying again, so there is no subscription to
          cancel.
        </p>
      </LegalSection>

      <LegalSection title="Cancelling">
        <p>
          You can stop using a plan at any time. Stopping does not by itself refund it: a plan runs
          until its time is up, and what is left of it lapses then. If you bought a plan by mistake
          and have not used it, ask for a refund as described below.
        </p>
      </LegalSection>

      <LegalSection title="When we refund in full">
        <ul>
          <li>
            <strong>An unused plan, within 7 days.</strong> If you ask within 7 days of buying it,
            and nothing of the plan has been used (no CV screened, opening created or AI phone
            screen sent against it), we refund it in full.
          </li>
          <li>
            <strong>Charged, but no plan.</strong> If your payment went through and the plan did not
            appear on your account within 24 hours, we refund it in full, or give you the plan,
            whichever you prefer.
          </li>
          <li>
            <strong>Charged twice.</strong> If you were charged more than once for one purchase, we
            refund every extra charge.
          </li>
          <li>
            <strong>Our failure.</strong> If HR Mitra was unavailable, through our fault, for a
            large part of a plan&apos;s time, we extend the plan or refund the share you could not
            use, as you choose.
          </li>
        </ul>
      </LegalSection>

      <LegalSection title="What is not refunded">
        <ul>
          <li>
            A plan that has been used, in part or in full, except under &ldquo;Our failure&rdquo;.
          </li>
          <li>A plan whose time has ended, and whatever of it was left unused.</li>
          <li>
            A plan on an account suspended for breaking our{' '}
            <Link to={paths.terms} className="font-medium text-primary underline">
              Terms of Service
            </Link>
            .
          </li>
        </ul>
        <p>Nothing here limits a refund the law entitles you to.</p>
      </LegalSection>

      <LegalSection title="How to ask">
        <p>
          Write to us through the{' '}
          <Link
            to={`${paths.contact}?topic=BILLING`}
            className="font-medium text-primary underline"
          >
            contact page
          </Link>
          , choosing &ldquo;Plans and payment&rdquo;, from the email address on your account. Tell
          us the date of the payment and, if you have it, the payment ID from your receipt. We reply
          within 2 business days.
        </p>
      </LegalSection>

      <LegalSection title="How refunds are paid">
        <p>
          An approved refund is sent back to the payment method you used (card, UPI, net banking or
          wallet) within 2 business days of our reply. Your bank or card issuer usually shows it
          within 5 to 7 business days after that. When a plan is refunded, it ends straight away.
        </p>
      </LegalSection>

      <LegalSection title="Changes">
        <p>
          We will say here, with a new date, when this policy changes. A change never applies to a
          plan you have already bought.
        </p>
      </LegalSection>
    </LegalLayout>
  );
}
