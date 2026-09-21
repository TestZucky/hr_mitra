import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';

export function FinalCta() {
  return (
    <section className="bg-surface-dark px-6 py-18 text-center md:py-25">
      <div className="mx-auto max-w-[560px]">
        <h2 className="mb-5 text-[32px] leading-[1.12] font-bold tracking-[-1.8px] text-white md:text-[46px]">
          Your next shortlist shouldn't take all day.
        </h2>
        <p className="mb-9 text-[17px] leading-[1.65] text-ink-muted">
          Try your first 5 resumes free. No credit card. No setup. No commitment.
        </p>
        <Link
          to={paths.signup}
          className={cn(buttonStyles(), 'px-7 py-3.5 text-[16px] font-semibold tracking-[-0.3px]')}
        >
          Start Screening Free
        </Link>
        {/* `ink-muted`, not the design's fainter grey: that tone on this
            near-black is about 1.9:1, which is not readable. */}
        <p className="mt-4 text-[13px] text-ink-muted">
          First 5 resumes free · ₹8/resume after that · Cancel anytime
        </p>
      </div>
    </section>
  );
}
