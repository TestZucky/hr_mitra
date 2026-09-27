import {
  Brain,
  FileSearch,
  Gavel,
  ListFilter,
  PhoneCall,
  Sparkles,
  type LucideIcon,
} from 'lucide-react';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

/**
 * Two roads carrying the same hundred CVs to the same two people worth
 * interviewing. Both roads stop there, because that is where the product
 * stops: this is pre-screening, and who gets hired is still the HR's call.
 *
 * The argument is the shape, not the sentences: one road is dashed, stops five
 * times and loses people between the stops; the other is a lit line straight
 * through one machine. So the copy stays out of the way, an eyebrow, a
 * number, and one short line under each road.
 *
 * Every traveller is a rail spanning its lane with a dot pinned to the rail's
 * left edge. Moving the rail by a percentage moves the dot by that share of
 * the lane, which keeps the journey fluid at any width and on the compositor,
 * with nothing measured in JavaScript. The station positions below are the
 * same percentages the keyframes stop at; change one and the other has to
 * change with it.
 *
 * On this near-black the greys from the product palette land around 3.7:1, so
 * every piece of text here is white at an opacity instead.
 */
interface Station {
  label: string;
  icon: LucideIcon;
  /** Where it sits along the lane, matching a stop in `lane-manual`. */
  at: string;
}

const MANUAL_STATIONS: Station[] = [
  { label: 'Read', icon: FileSearch, at: '10%' },
  { label: 'Understand', icon: Brain, at: '30%' },
  { label: 'Shortlist', icon: ListFilter, at: '50%' },
  { label: 'Call', icon: PhoneCall, at: '70%' },
  { label: 'Decide', icon: Gavel, at: '90%' },
];

interface Traveller {
  delay: string;
  /** Leaves the road between the call and the decision. */
  lost?: boolean;
}

const MANUAL_TRAVELLERS: Traveller[] = [
  { delay: '0s' },
  { delay: '1.7s', lost: true },
  { delay: '3.4s' },
  { delay: '5.1s', lost: true },
  { delay: '6.8s' },
  { delay: '8.5s' },
];

/** Eight at a third of the manual pace: our road is never empty. */
const MITRA_TRAVELLERS: Traveller[] = [
  { delay: '0s' },
  { delay: '0.35s' },
  { delay: '0.7s' },
  { delay: '1.05s' },
  { delay: '1.4s' },
  { delay: '1.75s' },
  { delay: '2.1s' },
  { delay: '2.45s' },
];

/*
 * Five stations will not fit on a phone between two counts, so below `md` the
 * road takes the full width of the card and the counts sit above it as their
 * own row. One set of markup does both: the lane is `basis-full` and ordered
 * last until there is room, where it becomes the middle of a single line.
 */
const ROW = 'flex flex-wrap items-center gap-x-3 gap-y-3 md:flex-nowrap md:gap-5';
const LANE = 'relative order-3 h-16 min-w-0 basis-full md:order-2 md:h-20 md:flex-1';
const END = 'order-2 ml-auto md:order-3 md:ml-0';
const STATION =
  'absolute top-1/2 z-10 flex size-8 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full md:size-9';
/* Under the station rather than on it, and only where there is room: at phone
   width five words on one road collide. The icons still read without them. */
const STATION_LABEL =
  'absolute top-[calc(50%+22px)] hidden -translate-x-1/2 text-[9px] font-bold tracking-[0.6px] whitespace-nowrap text-white/50 uppercase sm:block md:top-[calc(50%+26px)]';
const EYEBROW = 'text-[10.5px] font-bold tracking-[1.2px] uppercase';
const TRAVELLER =
  'absolute top-1/2 left-0 size-[7px] -translate-x-1/2 -translate-y-1/2 rounded-full';
const FOOTNOTE = 'mt-5 text-[13.5px] leading-[1.6] text-white/70';

interface NodeProps {
  value: string;
  unit: string;
  bright?: boolean;
  className?: string;
}

/** The count at either end of a road: the number loud, the noun quiet. */
function Node({ value, unit, bright, className }: NodeProps) {
  return (
    <div
      className={`shrink-0 rounded-xl border px-2.5 py-2 text-center md:px-5 md:py-3.5 ${
        bright
          ? 'border-primary bg-primary/15 shadow-[0_0_40px_-8px_rgba(26,107,74,0.85)]'
          : 'border-line-dark bg-white/[0.04]'
      } ${className ?? ''}`}
    >
      <div
        className={`text-[22px] leading-none font-bold tracking-[-1.2px] tabular-nums md:text-[38px] md:tracking-[-1.4px] ${
          bright ? 'text-primary-soft' : 'text-white'
        }`}
      >
        {value}
      </div>
      <div className="mt-1 text-[9.5px] font-semibold tracking-[0.7px] text-white/55 uppercase">
        {unit}
      </div>
    </div>
  );
}

export function Difference() {
  return (
    <section
      id="difference"
      className="scroll-mt-15 overflow-hidden bg-surface-dark px-5 py-16 md:px-8 md:py-24"
    >
      <div className="mx-auto max-w-[900px]">
        <Reveal>
          <SectionHeading
            title={<span className="text-white">What makes us different?</span>}
            lead="Same hundred CVs. Same two people worth interviewing. One of these takes your whole week."
            center
            className="mb-14 [&>p]:max-w-[640px] [&>p]:text-white/70"
          />
        </Reveal>

        {/* The old road */}
        <Reveal>
          <div className="rounded-2xl border border-dashed border-line-dark p-5 md:p-7">
            <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <span className={`${EYEBROW} text-white/55`}>The old way</span>
              <span className="text-[15px] font-bold tracking-[-0.4px] text-reject-line tabular-nums md:text-[17px]">
                12+ hours
              </span>
            </div>

            <div className={ROW}>
              <Node value="100" unit="CVs" />
              <Node value="2" unit="worth interviewing" className={END} />

              <div className={LANE}>
                <span className="absolute inset-x-0 top-1/2 -translate-y-1/2 border-t border-dashed border-line-dark" />

                {MANUAL_STATIONS.map(({ label, icon: Icon, at }) => (
                  <span key={label}>
                    <span
                      style={{ left: at }}
                      className={`${STATION} border border-line-dark bg-surface-dark`}
                    >
                      <Icon size={14} strokeWidth={1.75} className="text-white/60" aria-hidden />
                    </span>
                    <span style={{ left: at }} className={STATION_LABEL}>
                      {label}
                    </span>
                  </span>
                ))}

                {MANUAL_TRAVELLERS.map(({ delay, lost }) => (
                  <span
                    key={delay}
                    aria-hidden
                    style={{ animationDelay: delay }}
                    className="absolute inset-0 animate-lane-manual motion-reduce:hidden"
                  >
                    <span
                      style={{ animationDelay: delay }}
                      className={`${TRAVELLER} ${lost ? 'animate-dropoff bg-reject' : 'bg-white/70'}`}
                    />
                  </span>
                ))}
              </div>
            </div>

            <p className={FOOTNOTE}>
              Read everything. Think it over. Call a few.{' '}
              <span className="text-reject-line">Lose the rest on the way.</span>
            </p>
          </div>
        </Reveal>

        {/* Ours */}
        <Reveal delay={140}>
          <div className="mt-4 rounded-2xl border border-primary/50 bg-primary/[0.07] p-5 md:mt-5 md:p-7">
            <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <span className={`${EYEBROW} text-primary-soft`}>With HR Mitra</span>
              <span className="text-[15px] font-bold tracking-[-0.4px] text-primary-soft tabular-nums md:text-[17px]">
                Under an hour
              </span>
            </div>

            <div className={ROW}>
              <Node value="100" unit="CVs" />

              {/* Lit as the CVs land in the machine rather than on a clock of
                  its own: `arrive` and `lane-mitra` share the same six seconds. */}
              <div className={`relative shrink-0 ${END}`}>
                <span
                  aria-hidden
                  className="absolute -inset-2 animate-arrive rounded-2xl bg-primary/35 blur-xl motion-reduce:hidden"
                />
                <div className="relative">
                  <Node value="2" unit="best interview fits" bright />
                </div>
              </div>

              <div className={LANE}>
                <span className="absolute inset-x-0 top-1/2 h-[3px] -translate-y-1/2 rounded-full bg-gradient-to-r from-primary/25 via-primary to-primary-soft" />

                <span
                  className={`${STATION} left-1/2 border border-primary bg-primary shadow-[0_0_30px_-4px_rgba(26,107,74,0.95)]`}
                >
                  <Sparkles size={16} strokeWidth={2} className="text-white" aria-hidden />
                </span>
                <span className={`${STATION_LABEL} left-1/2 text-primary-soft`}>HR Mitra</span>

                {MITRA_TRAVELLERS.map(({ delay }) => (
                  <span
                    key={delay}
                    aria-hidden
                    style={{ animationDelay: delay }}
                    className="absolute inset-0 animate-lane-mitra motion-reduce:hidden"
                  >
                    <span className={`${TRAVELLER} bg-primary-soft`} />
                  </span>
                ))}
              </div>
            </div>

            <p className={FOOTNOTE}>
              Every CV screened. The shortlist called for you.{' '}
              <span className="text-primary-soft">Nobody good gets missed.</span>
            </p>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
