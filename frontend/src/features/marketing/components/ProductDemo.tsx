import { DashboardPreview } from './DashboardPreview';
import { Reveal } from './Reveal';

/**
 * The hero takes the whole first screen, so the product arrives on the second
 * one — on its own, with a single line over it and nothing else competing for
 * the same glance. The screen itself does the talking, and it is animated:
 * what it has to show is a list sorting itself out, which is a thing that
 * happens rather than a thing that looks like anything.
 */
export function ProductDemo() {
  return (
    <section
      id="demo"
      className="scroll-mt-15 border-y border-line-soft bg-surface-muted px-5 pt-14 pb-16 md:px-8 md:pt-16 md:pb-22"
    >
      <div className="mx-auto max-w-[880px]">
        <Reveal>
          <p className="mb-9 text-center text-[20px] leading-[1.3] font-bold tracking-[-0.9px] text-balance text-ink-strong md:text-[26px]">
            Upload the pile. Watch the shortlist build itself.
          </p>
        </Reveal>
        <Reveal delay={120}>
          <DashboardPreview />
        </Reveal>
      </div>
    </section>
  );
}
