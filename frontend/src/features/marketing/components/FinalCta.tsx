import { CV_PRICE_RUPEES, FREE_PLAN } from '@/features/plan/payAsYouScan';
import { CtaButton } from './CtaButton';

export function FinalCta() {
  return (
    <section className="bg-surface-dark px-6 py-18 text-center md:py-25">
      <div className="mx-auto max-w-[560px]">
        <h2 className="mb-5 text-[32px] leading-[1.12] font-bold tracking-[-1.8px] text-white md:text-[46px]">
          Your next shortlist shouldn't take all day.
        </h2>
        <p className="mb-9 text-[17px] leading-[1.65] text-ink-muted">
          Screening is free to use. No credit card. No setup. No commitment.
        </p>
        <CtaButton className="px-7 py-3.5 text-[16px]" />
        {/* `ink-muted`, not the design's fainter grey: that tone on this
            near-black is about 1.9:1, which is not readable. */}
        <p className="mt-4 text-[13px] text-ink-muted">
          Free: {FREE_PLAN.cvs} CVs, {FREE_PLAN.openings} openings, {FREE_PLAN.calls} AI phone
          screens · Pay As You Scan from ₹{CV_PRICE_RUPEES} a CV, coming soon
        </p>
      </div>
    </section>
  );
}
