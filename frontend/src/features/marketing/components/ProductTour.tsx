import { ChevronLeft, ChevronRight, Pause, Play } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { cn } from '@/lib/cn';
import { SCREENS, type Screen } from '../screens';
import { Reveal } from './Reveal';
import { ScreenFigure } from './ScreenFigure';
import { SectionHeading } from './SectionHeading';

interface Slide {
  key: string;
  label: string;
  title: string;
  screen: Screen;
}

const SLIDES: Slide[] = [
  {
    key: 'screen',
    label: 'Screen every CV',
    title: 'Every requirement checked against the CV',
    screen: SCREENS.cvScreening,
  },
  {
    key: 'rank',
    label: 'Rank candidates',
    title: 'Everyone ranked against your bar, with the reason',
    screen: SCREENS.candidates,
  },
  {
    key: 'call',
    label: 'AI phone screen',
    title: 'A first call with everyone who passes',
    screen: SCREENS.phoneScreen,
  },
  {
    key: 'day',
    label: 'Your day at a glance',
    title: 'What needs you, and how every opening is doing',
    screen: SCREENS.overview,
  },
];

/** Long enough to take a screen in. */
const SLIDE_MS = 5000;

/**
 * The product, one large screen at a time, moving on by itself
 * (2026-10-04, the user's design). It stops while the pointer is on it,
 * while it has focus, after a swipe or a tap on its controls, while it is off
 * screen, and always for a reader who asked for less motion; the pause button
 * stops it for good, as moving content must be able to be stopped.
 *
 * A row that scrolls sideways, so a phone swipes it natively; the timer only
 * scrolls it to the next slide. Every screen is the same size (`screens.ts`).
 */
export function ProductTour() {
  const track = useRef<HTMLDivElement>(null);
  const [current, setCurrent] = useState(0);
  const [paused, setPaused] = useState(false);
  const [held, setHeld] = useState(false);
  const [inView, setInView] = useState(false);

  const goTo = (index: number) => scrollToSlide(track.current, index);

  useEffect(() => {
    const row = track.current;
    if (!row || typeof IntersectionObserver === 'undefined') return;
    const observer = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), {
      threshold: 0.4,
    });
    observer.observe(row);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const still =
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (paused || held || !inView || still) return;
    const timer = setTimeout(() => scrollToSlide(track.current, current + 1), SLIDE_MS);
    return () => clearTimeout(timer);
  }, [current, paused, held, inView]);

  // A pointer or a finger on it holds it; after a swipe it waits a few
  // seconds before it goes on, so it does not snatch the screen away.
  const hold = () => setHeld(true);
  const release = () => setHeld(false);

  return (
    <section id="screens" className="scroll-mt-15 px-5 py-14 md:px-8 md:py-22">
      <div className="mx-auto max-w-[1040px]">
        <Reveal>
          <SectionHeading title="See HR Mitra in action" center className="mb-10 md:mb-12" />
        </Reveal>

        <div
          role="region"
          aria-roledescription="carousel"
          aria-label="HR Mitra's screens"
          className="relative"
          onMouseEnter={hold}
          onMouseLeave={release}
          onFocus={hold}
          onBlur={release}
          onTouchStart={hold}
          onTouchEnd={() => setTimeout(release, 4000)}
        >
          <div
            ref={track}
            onScroll={(event) => {
              const row = event.currentTarget;
              setCurrent(Math.round(row.scrollLeft / row.clientWidth));
            }}
            className="-my-6 flex snap-x snap-mandatory [scrollbar-width:none] overflow-x-auto py-6 [&::-webkit-scrollbar]:hidden"
          >
            {SLIDES.map((slide, index) => (
              <div
                key={slide.key}
                role="group"
                aria-roledescription="slide"
                aria-label={`${index + 1} of ${SLIDES.length}: ${slide.label}`}
                className="w-full shrink-0 snap-center px-1"
              >
                <ScreenFigure screen={slide.screen} caption={false} />
                <div className="mt-5 text-center">
                  <p className="text-[12px] font-semibold tracking-[1px] text-primary uppercase">
                    {slide.label}
                  </p>
                  <p className="mt-1.5 text-[17px] font-semibold text-ink-strong md:text-[19px]">
                    {slide.title}
                  </p>
                </div>
              </div>
            ))}
          </div>

          {/* Beside the screen on a wide window; under it, with the dots, on
              a phone, where there is no room beside it. */}
          <button
            type="button"
            aria-label="Previous screen"
            onClick={() => goTo(current - 1)}
            className="absolute top-[38%] -left-5 hidden size-11 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full border border-line bg-surface text-ink shadow-md transition-colors hover:text-primary lg:-left-16 lg:flex"
          >
            <ChevronLeft size={20} aria-hidden />
          </button>
          <button
            type="button"
            aria-label="Next screen"
            onClick={() => goTo(current + 1)}
            className="absolute top-[38%] -right-5 hidden size-11 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full border border-line bg-surface text-ink shadow-md transition-colors hover:text-primary lg:-right-16 lg:flex"
          >
            <ChevronRight size={20} aria-hidden />
          </button>

          <div className="mt-5 flex items-center justify-center gap-1">
            {SLIDES.map((slide, index) => (
              // The dot is small; the button around it is a finger's width.
              <button
                key={slide.key}
                type="button"
                aria-label={`Show ${slide.label}`}
                aria-current={index === current}
                onClick={() => goTo(index)}
                className="cursor-pointer p-2"
              >
                <span
                  className={cn(
                    'block h-2 rounded-full transition-[width,background-color]',
                    index === current ? 'w-6 bg-primary' : 'w-2 bg-line-strong',
                  )}
                />
              </button>
            ))}
            <button
              type="button"
              aria-label={paused ? 'Play the slideshow' : 'Pause the slideshow'}
              onClick={() => setPaused((was) => !was)}
              className="ml-2 flex size-9 cursor-pointer items-center justify-center rounded-full text-ink-muted transition-colors hover:bg-surface-muted hover:text-ink"
            >
              {paused ? <Play size={15} aria-hidden /> : <Pause size={15} aria-hidden />}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}

/** Slides `row` to slide `index`, wrapping round at either end. */
function scrollToSlide(row: HTMLDivElement | null, index: number) {
  if (!row) return;
  const next = (index + SLIDES.length) % SLIDES.length;
  row.scrollTo({ left: next * row.clientWidth, behavior: 'smooth' });
}
