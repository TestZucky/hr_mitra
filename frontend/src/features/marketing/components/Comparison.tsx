import { CalendarCheck, Inbox, ListFilter, ScanSearch, type LucideIcon } from 'lucide-react';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

interface Stage {
  name: string;
  icon: LucideIcon;
  traditional: string;
  mitra: string;
  /** The Shortlisting row ends in the product's own three verdicts. */
  verdicts?: boolean;
}

const STAGES: Stage[] = [
  {
    name: 'Intake',
    icon: Inbox,
    traditional: '100 resumes arrive in your inbox and you open each one individually.',
    mitra: 'Set job requirements once and upload all CVs in bulk.',
  },
  {
    name: 'Processing',
    icon: ScanSearch,
    traditional: 'Read every resume for 5–7 minutes and attempt to compare from memory.',
    mitra: 'Pre-screening runs automatically; every resume is objectively scored and ranked.',
  },
  {
    name: 'Shortlisting',
    icon: ListFilter,
    traditional: 'Build a rough shortlist and second-guess your picks.',
    mitra: 'Review your ranked shortlist.',
    verdicts: true,
  },
  {
    name: 'Outcome',
    icon: CalendarCheck,
    traditional: 'A week later, the role is still unfilled.',
    mitra: 'Confidently interview only the strongest candidates.',
  },
];

const VERDICTS = [
  { label: 'PASS', className: 'border-pass-line bg-pass-tint text-pass' },
  { label: 'REVIEW', className: 'border-review-line bg-review-tint text-review' },
  { label: 'REJECT', className: 'border-reject-line bg-reject-tint text-reject' },
];

/**
 * A spine with the two ways of working facing each other across it. The stage
 * sits on the spine, so nothing has to be numbered: the reader's eye already
 * has the order from top to bottom, and a row is one moment in the process
 * seen from both sides rather than a cell in a table.
 *
 * The old way is drawn unfinished, in dashes with no surface under it; ours is
 * a solid card that sits above the page. That contrast does the arguing, which
 * leaves the copy free to simply say what happens.
 */
const ROW = 'grid gap-2.5 lg:grid-cols-[1fr_168px_1fr] lg:items-center lg:gap-0';
const OLD_WAY = 'rounded-[14px] border border-dashed border-line-strong px-5 py-4 lg:mr-5';
const NEW_WAY =
  'rounded-[14px] border border-primary-line bg-surface px-5 py-4 shadow-[0_10px_30px_-20px_rgba(10,10,8,0.4)] lg:ml-5';
const EYEBROW = 'mb-1.5 block text-[10.5px] font-bold tracking-[0.8px] uppercase';

export function Comparison() {
  return (
    <section
      id="comparison"
      className="scroll-mt-15 border-y border-line-soft bg-surface-muted px-5 py-14 md:px-8 md:py-22"
    >
      <div className="mx-auto max-w-[1100px]">
        <Reveal>
          <SectionHeading
            label="Before vs. After"
            title="The old way vs. the HR Mitra way"
            lead="See what changes when pre-screening happens automatically."
            className="mb-12"
          />
        </Reveal>

        {/* The headline numbers, each over the column it belongs to. */}
        <div className={`${ROW} mb-4`}>
          <Reveal from="left" delay={90} className="lg:order-1">
            <div className="rounded-[14px] border border-dashed border-reject-line bg-reject-tint/40 px-5 py-5 lg:mr-5 lg:text-right">
              <span className={`${EYEBROW} text-ink-subtle`}>Traditional screening</span>
              <p className="text-[26px] leading-none font-bold tracking-[-1px] text-reject tabular-nums">
                ~10–12 hours
              </p>
              <p className="mt-2 text-[13px] text-ink-muted">of uninterrupted reading</p>
            </div>
          </Reveal>

          <Reveal className="flex items-center justify-center lg:order-2">
            <span className="inline-flex size-11 items-center justify-center rounded-full border border-line bg-surface text-[11px] font-bold tracking-[0.5px] text-ink-subtle uppercase">
              vs
            </span>
          </Reveal>

          <Reveal from="right" delay={90} className="lg:order-3">
            <div className="rounded-[14px] border border-primary bg-primary-tint px-5 py-5 lg:ml-5">
              <span className={`${EYEBROW} text-primary`}>HR Mitra</span>
              <p className="text-[26px] leading-none font-bold tracking-[-1px] text-primary tabular-nums">
                ~30 minutes
              </p>
              <p className="mt-2 text-[13px] text-primary/80">to review your shortlist</p>
            </div>
          </Reveal>
        </div>

        {/* One rail for the whole stack, masked wherever a stage marker sits on
            it, so the four stages read as one process rather than four rows. */}
        <div className="relative space-y-3">
          <span
            aria-hidden
            className="absolute inset-y-4 left-1/2 hidden w-px -translate-x-1/2 bg-line lg:block"
          />

          {/*
            No stagger between the stages any more, and no wrapper watching the
            whole stack: every cell watches its own position, so the stages
            unwrap one after another at the pace the reader scrolls rather than
            on a clock that started when the first one appeared.

            Within a stage the marker lands first and the two sides part from
            the spine, left and right, 90ms behind it.
          */}
          {STAGES.map(({ name, icon: Icon, traditional, mitra, verdicts }) => (
            <div key={name} className={`${ROW} group/row`}>
              <Reveal className="flex items-center lg:order-2 lg:justify-center">
                <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface py-1.5 pr-3.5 pl-2.5 transition-colors duration-300 ease-out group-hover/row:border-primary-line">
                  <Icon size={14} strokeWidth={2} className="text-primary" aria-hidden />
                  <span className="text-[11px] font-bold tracking-[0.7px] text-ink-strong uppercase">
                    {name}
                  </span>
                </span>
              </Reveal>

              <Reveal from="left" delay={90} className="lg:order-1">
                <div className={`${OLD_WAY} lg:text-right`}>
                  <span className={`${EYEBROW} text-ink-subtle`}>Traditional</span>
                  <p className="text-[14px] leading-[1.6] text-ink-muted">{traditional}</p>
                </div>
              </Reveal>

              <Reveal from="right" delay={90} className="lg:order-3">
                <div className={NEW_WAY}>
                  <span className={`${EYEBROW} text-primary`}>HR Mitra</span>
                  <p className="text-[14px] leading-[1.6] font-medium text-ink">{mitra}</p>
                  {verdicts && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {VERDICTS.map(({ label, className }) => (
                        <span
                          key={label}
                          className={`rounded-[5px] border px-2 py-[3px] text-[10.5px] font-bold tracking-[0.5px] ${className}`}
                        >
                          {label}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </Reveal>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
