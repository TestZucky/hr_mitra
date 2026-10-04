import { useRef, useState, type KeyboardEvent } from 'react';
import { cn } from '@/lib/cn';
import { SCREENS, type Screen } from '../screens';
import { Reveal } from './Reveal';
import { ScreenFigure } from './ScreenFigure';
import { SectionHeading } from './SectionHeading';

interface Stop {
  key: string;
  label: string;
  title: string;
  body: string;
  screen: Screen;
}

const STOPS: Stop[] = [
  {
    key: 'screen',
    label: 'Screen every CV',
    title: 'Every requirement checked against the CV',
    body: 'Each CV is read in full against what the role needs. You see which requirements are met and which are not, with the evidence from the CV.',
    screen: SCREENS.cvScreening,
  },
  {
    key: 'rank',
    label: 'Rank candidates',
    title: 'Everyone ranked against your bar',
    body: 'Pass, review or reject, each with the reason in one line. Change the bar and the list re-sorts itself.',
    screen: SCREENS.candidates,
  },
  {
    key: 'call',
    label: 'AI phone screen',
    title: 'A first call with everyone who passes',
    body: 'A score, a summary, what looked good, what to check next, and every answer with what it showed. You decide what happens next.',
    screen: SCREENS.phoneScreen,
  },
  {
    key: 'day',
    label: 'Your day at a glance',
    title: 'What needs you, and nothing else',
    body: 'The decisions waiting for you and how every opening is doing, the moment you sign in.',
    screen: SCREENS.overview,
  },
];

/**
 * The product, one screen at a time (2026-10-04, in place of a grid of four
 * small screens). On a wide screen, tabs on the left and one large screen on
 * the right; on a phone, cards to swipe, each screen at the full width. Only
 * the screen in view is downloaded: the others are `loading="lazy"` and
 * hidden, so they load when chosen.
 */
export function ProductTour() {
  const [active, setActive] = useState(0);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);

  const onKey = (event: KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const next = (active + step + STOPS.length) % STOPS.length;
    setActive(next);
    tabs.current[next]?.focus();
  };

  return (
    <section id="screens" className="scroll-mt-15 px-5 py-14 md:px-8 md:py-22">
      <div className="mx-auto max-w-[1180px]">
        <Reveal>
          <SectionHeading
            title="See HR Mitra in action"
            lead="Real screens from the product, shown with a demo account and made-up candidates."
            center
            className="mb-10 md:mb-14"
          />
        </Reveal>

        {/* Wide screens: tabs and one large screen. */}
        <div className="hidden gap-10 lg:grid lg:grid-cols-[320px_1fr] lg:items-start">
          <div
            role="tablist"
            aria-label="Parts of HR Mitra"
            aria-orientation="vertical"
            onKeyDown={onKey}
          >
            {STOPS.map((stop, index) => {
              const selected = index === active;
              return (
                <button
                  key={stop.key}
                  ref={(button) => {
                    tabs.current[index] = button;
                  }}
                  type="button"
                  role="tab"
                  id={`tour-tab-${stop.key}`}
                  aria-selected={selected}
                  aria-controls={`tour-panel-${stop.key}`}
                  tabIndex={selected ? 0 : -1}
                  onClick={() => setActive(index)}
                  className={cn(
                    'mb-2 block w-full cursor-pointer rounded-xl border p-5 text-left transition-colors',
                    selected
                      ? 'border-primary-line bg-primary-tint'
                      : 'border-transparent hover:bg-surface-muted',
                  )}
                >
                  <span
                    className={cn(
                      'text-[12px] font-semibold tracking-[1px] uppercase',
                      selected ? 'text-primary' : 'text-ink-muted',
                    )}
                  >
                    {stop.label}
                  </span>
                  <span className="mt-1.5 block text-[16px] font-semibold text-ink-strong">
                    {stop.title}
                  </span>
                  {selected && (
                    <span className="mt-2 block text-[14px] leading-[1.6] text-ink-body">
                      {stop.body}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
          {STOPS.map((stop, index) => (
            <div
              key={stop.key}
              role="tabpanel"
              id={`tour-panel-${stop.key}`}
              aria-labelledby={`tour-tab-${stop.key}`}
              hidden={index !== active}
            >
              <ScreenFigure screen={stop.screen} />
            </div>
          ))}
        </div>

        {/* Phones and tablets: cards to swipe, one screen at the full width. */}
        <PhoneTour />
      </div>
    </section>
  );
}

function PhoneTour() {
  const [shown, setShown] = useState(0);
  const track = useRef<HTMLDivElement>(null);

  const goTo = (index: number) => {
    const card = track.current?.children[index] as HTMLElement | undefined;
    track.current?.scrollTo({ left: card?.offsetLeft ?? 0, behavior: 'smooth' });
  };

  return (
    <div className="lg:hidden">
      <div
        ref={track}
        onScroll={(event) => {
          const row = event.currentTarget;
          setShown(Math.round(row.scrollLeft / row.clientWidth));
        }}
        className="-mx-5 flex snap-x snap-mandatory [scrollbar-width:none] gap-4 overflow-x-auto scroll-smooth px-5 pb-2 md:-mx-8 md:px-8 [&::-webkit-scrollbar]:hidden"
        aria-label="Parts of HR Mitra, swipe for more"
        role="region"
      >
        {STOPS.map((stop) => (
          <div key={stop.key} className="w-full shrink-0 snap-center">
            <p className="text-[12px] font-semibold tracking-[1px] text-primary uppercase">
              {stop.label}
            </p>
            <h3 className="mt-1.5 text-[18px] font-semibold text-ink-strong">{stop.title}</h3>
            <p className="mt-2 mb-5 text-[15px] leading-[1.6] text-ink-body">{stop.body}</p>
            <ScreenFigure screen={stop.screen} />
          </div>
        ))}
      </div>
      <div className="mt-3 flex justify-center">
        {STOPS.map((stop, index) => (
          // The dot is small; the button around it is a finger's width.
          <button
            key={stop.key}
            type="button"
            aria-label={`Show ${stop.label}`}
            aria-current={index === shown}
            onClick={() => goTo(index)}
            className="cursor-pointer p-2"
          >
            <span
              className={cn(
                'block h-2 rounded-full transition-[width,background-color]',
                index === shown ? 'w-6 bg-primary' : 'w-2 bg-line-strong',
              )}
            />
          </button>
        ))}
      </div>
    </div>
  );
}
