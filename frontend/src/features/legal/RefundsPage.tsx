import { Link } from 'react-router';
import { paths } from '@/routes/paths';
import { LegalLayout, LegalSection } from './LegalLayout';

/**
 * When a Pay As You Scan purchase can be refunded, written for the HR who
 * bought one. Required before a payment provider will take payments for us,
 * and linked from the footer, the pricing section and the terms.
 *
 * **The rules are the owner's to confirm** (drafted 2026-09-28, moved to Pay
 * As You Scan 2026-09-30, `docs/plans-and-credits.md`): a purchase unused
 * within seven days, a charge with no credits, a double charge, and our own
 * failure are refunded; credits that were used are not. Credits never expire,
 * so nothing lapses.
 */
export function RefundsPage() {
  return (
    <LegalLayout
      title="Refund and Cancellation Policy"
      intro="Last updated 30 September 2026. Pay As You Scan is not on sale yet; this applies to it once it is."
    >
      <LegalSection title="What you buy">
        <p>
          The Free plan costs nothing. With Pay As You Scan you buy a number of CV screens and AI
          phone screens, as <strong>one-off, prepaid purchases</strong>. They never renew by
          themselves and we never charge you again without you buying again, so there is no
          subscription to cancel. What you buy <strong>never expires</strong>.
        </p>
      </LegalSection>

      <LegalSection title="Cancelling">
        <p>
          You can stop using HR Mitra at any time. Stopping does not by itself refund a purchase:
          what is left of it stays on your account, for whenever you hire next. If you bought by
          mistake and have not used any of it, ask for a refund as described below.
        </p>
      </LegalSection>

      <LegalSection title="When we refund in full">
        <ul>
          <li>
            <strong>An unused purchase, within 7 days.</strong> If you ask within 7 days of buying
            it, and nothing of it has been used (no CV screened and no AI phone screen sent against
            it), we refund it in full.
          </li>
          <li>
            <strong>Charged, but nothing added.</strong> If your payment went through and the CV
            screens and phone screens did not appear on your account within 24 hours, we refund it
            in full, or add them, whichever you prefer.
          </li>
          <li>
            <strong>Charged twice.</strong> If you were charged more than once for one purchase, we
            refund every extra charge.
          </li>
          <li>
            <strong>Our failure.</strong> A CV we could not read, and an AI phone screen link that
            was never used, give their credit back to your account by themselves. If something else
            failed through our fault, we add back what it used or refund it, as you choose.
          </li>
        </ul>
      </LegalSection>

      <LegalSection title="What is not refunded">
        <ul>
          <li>
            CV screens and AI phone screens that have been used, except under &ldquo;Our
            failure&rdquo;.
          </li>
          <li>
            A purchase that has been partly used, or is more than 7 days old. What is left of it
            stays yours to use, since it never expires.
          </li>
          <li>
            A purchase on an account suspended for breaking our{' '}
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
          within 5 to 7 business days after that. When a purchase is refunded, its CV screens and
          phone screens are removed from your account straight away.
        </p>
      </LegalSection>

      <LegalSection title="Changes">
        <p>
          We will say here, with a new date, when this policy changes. A change never applies to a
          purchase you have already made.
        </p>
      </LegalSection>
    </LegalLayout>
  );
}
