import { LegalLayout, LegalSection } from './LegalLayout';

/**
 * No refunds, said plainly (2026-10-02). Pay As You Scan credits are
 * prepaid and never expire, so there is nothing to refund for now; a full
 * refund and cancellation policy is written when the payment gateway is
 * added. Kept at `/refunds`, where the footer, the pricing section and the
 * terms link, so the policy has one home when it comes back.
 */
export function RefundsPage() {
  return (
    <LegalLayout
      title="Refunds"
      intro="Last updated 2 October 2026. Pay As You Scan is not on sale yet."
    >
      <LegalSection title="No refunds">
        <p>
          The Free plan costs nothing. Pay As You Scan, once it is on sale, is a{' '}
          <strong>one-off, prepaid purchase</strong> of CV screens and AI phone screens. What you
          buy <strong>never expires</strong> and never renews by itself, so it stays yours for
          whenever you hire next. <strong>Purchases are not refunded.</strong>
        </p>
        <p>
          A CV we could not read, and an AI phone screen link that was never used, give their credit
          back to your account by themselves.
        </p>
        <p>Nothing here limits a refund the law entitles you to.</p>
      </LegalSection>
    </LegalLayout>
  );
}
