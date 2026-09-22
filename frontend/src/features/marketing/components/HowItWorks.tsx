import { cn } from '@/lib/cn';
import { useMediaQuery } from '@/lib/useMediaQuery';
import { useScrollProgress } from '@/lib/useScrollProgress';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

const STEPS = [
  {
    number: 1,
    title: 'Create a job',
    description: 'Set title, salary, location, experience. Upload or paste the JD.',
  },
  {
    number: 2,
    title: 'Upload CVs',
    description: 'Drop up to 50 PDFs at once. HR Mitra queues them automatically.',
  },
  {
    number: 3,
    title: 'Pre-screening runs',
    description: 'Every resume is scored against your requirements in minutes.',
  },
  {
    number: 4,
    title: 'Review shortlist',
    description: 'See candidates ranked PASS / REVIEW / REJECT with evidence.',
  },
];

/**
 * The line runs marker to marker, so it is divided into one fewer segment than
 * there are steps, and each step sits at its own fraction along it.
 */
const SEGMENTS = STEPS.length - 1;

export function HowItWorks() {
  const { ref, progress } = useScrollProgress<HTMLOListElement>();
  const stillMotion = useMediaQuery('(prefers-reduced-motion: reduce)');

  // Asked for less motion: the timeline is simply finished, every step lit and
  // the line drawn, rather than something that has to be scrolled to be read.
  const filled = stillMotion ? 1 : progress;

  return (
    <section
      id="how-it-works"
      className="scroll-mt-15 border-y border-line-soft bg-surface-muted px-5 py-14 md:px-8 md:py-22"
    >
      <div className="mx-auto max-w-[1100px]">
        <Reveal>
          <SectionHeading
            label="How It Works"
            title="Four steps. Done."
            lead="No training, no config, no setup days. Start screening in under 5 minutes."
            center
            className="mb-14"
          />
        </Reveal>

        {/*
          The whole timeline is drawn from one number: how far the reader has
          scrolled through this list. The line fills with them, and each step
          lights up as the line reaches it, so the sequence is theirs to drive
          rather than an animation that played before they arrived.

          Two layouts from one list: markers in a rail down the left with the
          line running vertically below `lg`, and a single row with the line
          running across from `lg` up.
        */}
        <ol ref={ref} className="relative grid gap-y-9 lg:grid-cols-4 lg:gap-0">
          {STEPS.map((step, index) => {
            const reached = filled >= index / SEGMENTS;
            // How much of the line leaving this step has been drawn.
            const segmentFill = Math.min(1, Math.max(0, filled * SEGMENTS - index));

            return (
              <li
                key={step.number}
                className="group relative grid grid-cols-[40px_1fr] items-start gap-4 lg:block lg:px-5 lg:text-center"
              >
                {index < SEGMENTS && (
                  <>
                    {/* Vertical connector: from under this marker, across the
                        row gap, to the top of the next one. */}
                    <span
                      aria-hidden
                      className="absolute top-10 -bottom-9 left-5 w-px -translate-x-1/2 bg-primary-soft lg:hidden"
                    >
                      <span
                        className="block h-full w-full origin-top bg-primary transition-transform duration-150 ease-out"
                        style={{ transform: `scaleY(${segmentFill})` }}
                      />
                    </span>

                    {/* Horizontal connector: this marker's centre to the next
                        one's, which is half this cell's width past its edge. */}
                    <span
                      aria-hidden
                      className="absolute top-5 left-1/2 hidden h-px bg-primary-soft lg:-right-1/2 lg:block"
                    >
                      <span
                        className="block h-full w-full origin-left bg-primary transition-transform duration-150 ease-out"
                        style={{ transform: `scaleX(${segmentFill})` }}
                      />
                    </span>
                  </>
                )}

                <div className="relative flex justify-center lg:mb-4.5">
                  {/* The pulse, behind the marker and only while hovered. Sized
                      to the marker rather than the wrapper, which is a whole
                      column wide once the layout goes horizontal. */}
                  <span
                    aria-hidden
                    className="absolute top-0 left-1/2 size-10 -translate-x-1/2 rounded-full bg-primary/25 opacity-0 transition-opacity duration-300 group-hover:animate-ping group-hover:opacity-100 motion-reduce:hidden"
                  />
                  {/* Waiting, then lit as the line arrives. The outline is the
                      mask that lets the line pass behind without touching. */}
                  <div
                    className={cn(
                      'relative z-10 flex size-10 items-center justify-center rounded-full outline-6 outline-surface-muted',
                      'transition-[background-color,border-color,color,scale,box-shadow] duration-500 ease-reveal',
                      reached
                        ? 'border border-primary bg-primary text-white'
                        : 'border border-line-strong bg-surface text-ink-subtle',
                      'group-hover:scale-110 group-hover:shadow-[0_8px_20px_-4px_rgba(26,107,74,0.5)]',
                    )}
                  >
                    <span className="text-[14px] font-bold tabular-nums">{step.number}</span>
                  </div>
                </div>

                {/* The copy lifts onto a card of its own on hover. The shadow
                    needs a surface to sit on, so the white panel arrives with
                    it. */}
                <div
                  className={cn(
                    'rounded-xl px-3 py-2 transition-[opacity,translate,background-color,box-shadow] duration-500 ease-reveal',
                    reached ? 'opacity-100' : 'opacity-55',
                    'group-hover:-translate-y-[3px] group-hover:bg-surface group-hover:shadow-[0_12px_30px_-16px_rgba(10,10,8,0.3)]',
                    'motion-reduce:opacity-100 motion-reduce:transition-none',
                  )}
                >
                  <h3 className="mb-2 text-[15px] font-semibold tracking-[-0.2px] text-ink-strong">
                    {step.title}
                  </h3>
                  <p className="text-[13px] leading-[1.65] text-ink-muted">{step.description}</p>
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
