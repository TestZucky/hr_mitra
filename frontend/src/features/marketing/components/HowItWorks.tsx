import { HiringFlow } from '@/components/HiringFlow';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

/**
 * The flow a visitor signs up for, drawn rather than told: what they do, what
 * the AI does on its own, and where it comes back to them. The same drawing
 * the overview shows once they are in.
 */
export function HowItWorks() {
  return (
    <section
      id="how-it-works"
      className="scroll-mt-15 border-y border-line-soft bg-surface-muted px-5 py-14 md:px-8 md:py-22"
    >
      <div className="mx-auto max-w-[1100px]">
        <Reveal>
          <SectionHeading
            title="How it works"
            lead="You add the opening and the CVs. The AI does the rest."
            center
            className="mb-12"
          />
        </Reveal>
        <Reveal>
          <HiringFlow className="mx-auto max-w-[860px]" />
        </Reveal>
      </div>
    </section>
  );
}
