import { Clock, FileText, Users, type LucideIcon } from 'lucide-react';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

const PROBLEMS: { number: string; icon: LucideIcon; title: string; body: string }[] = [
  {
    number: '01',
    icon: FileText,
    title: 'Too many resumes',
    body: "A single job post attracts 100–400 applications. Reading every one isn't screening. It's endurance.",
  },
  {
    number: '02',
    icon: Users,
    title: 'Inconsistent decisions',
    body: "By resume #87, you've forgotten resume #12. Fatigue distorts judgment. Good candidates get missed.",
  },
  {
    number: '03',
    icon: Clock,
    title: 'Hours lost before interviews',
    body: "By the time you've shortlisted from 200 CVs, half a week is gone. And the role is still unfilled.",
  },
];

/**
 * The heading arrives first and the cards follow one after another, 90ms apart.
 * Small enough that the eye reads it as a single movement left to right, large
 * enough that it is a cascade and not three things appearing at once.
 */
const STAGGER_MS = 90;

export function Problem() {
  return (
    <section className="px-5 py-14 md:px-8 md:py-22">
      <div className="mx-auto max-w-[1100px]">
        <Reveal>
          <SectionHeading
            label="The Problem"
            title={
              <>
                Your job is hiring. <br className="hidden md:inline" />
                Not reading 200 resumes.
              </>
            }
            lead="Manual resume screening doesn't just take time. It degrades the quality of your shortlist."
            className="mb-13"
          />
        </Reveal>

        <div className="grid gap-4 md:grid-cols-3">
          {PROBLEMS.map(({ number, icon: Icon, title, body }, index) => (
            // The heading has a head start, so the first card lands as the
            // reader's eye is arriving rather than before it.
            <Reveal key={number} delay={(index + 1) * STAGGER_MS}>
              {/* h-full because the card, not this wrapper, is what the reader
                  sees as the box: without it the three stop matching height. */}
              <article className="group relative h-full overflow-hidden rounded-[14px] border border-line bg-surface p-6 transition-[translate,border-color,box-shadow] duration-300 ease-out hover:-translate-y-[3px] hover:border-line-strong hover:shadow-[0_12px_32px_-16px_rgba(10,10,8,0.22)] motion-reduce:transition-none motion-reduce:hover:translate-y-0">
                {/* A hairline that draws itself across the top edge on hover.
                    Scaled rather than widened so it is a compositor-only
                    animation, and faded to transparent so it reads as light
                    catching the edge rather than a progress bar. */}
                <span
                  aria-hidden
                  className="absolute inset-x-0 top-0 h-px origin-left scale-x-0 bg-gradient-to-r from-primary to-transparent transition-transform duration-500 ease-reveal group-hover:scale-x-100 motion-reduce:transition-none"
                />

                <div className="mb-5 flex items-start justify-between">
                  {/* Barely there until the card is hovered, when it picks up
                      the brand tint — the numeral is an index, not a headline. */}
                  <span className="text-[32px] leading-none font-extrabold tracking-[-2px] text-line-soft tabular-nums transition-colors duration-300 ease-out group-hover:text-primary-line">
                    {number}
                  </span>
                  <Icon
                    size={18}
                    strokeWidth={1.75}
                    className="text-ink-subtle transition-colors duration-300 ease-out group-hover:text-primary"
                    aria-hidden
                  />
                </div>
                <h3 className="mb-2.5 text-[16px] font-semibold tracking-[-0.3px] text-ink-strong">
                  {title}
                </h3>
                <p className="text-[14px] leading-[1.65] text-ink-muted">{body}</p>
              </article>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
