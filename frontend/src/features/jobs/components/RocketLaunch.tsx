import { Rocket } from 'lucide-react';
import { useEffect, useRef } from 'react';

/** How long the screen is held before the list replaces it. Long enough for
 * the flight to finish, short enough that nobody is waiting for it. */
const FLIGHT_MS = 1750;

/** Where each spark is thrown off the pad, as a transform. Eight of them,
 * deliberately uneven — evenly spaced sparks read as a loading spinner. */
const SPARKS = [
  'translate(-62px, 30px)',
  'translate(-40px, 52px)',
  'translate(-12px, 64px)',
  'translate(18px, 58px)',
  'translate(44px, 40px)',
  'translate(64px, 16px)',
  'translate(-70px, 8px)',
  'translate(30px, 70px)',
];

/**
 * The opening leaving the pad, across the whole screen.
 *
 * **Decoration, and nothing else.** The opening is already created by the time
 * this renders — the request came back before the form handed over — so every
 * frame of this can be removed and nothing is lost. That is what lets
 * `motion-reduce` keep the sentence and drop the flight, and why the only
 * thing on a timer is when the list appears.
 *
 * It replaced a toast that played *on* the list. A congratulation sitting in
 * the corner of the screen you were going to anyway is a notification; this is
 * the half-second between pressing the button and the product being of use,
 * which is the one moment worth marking.
 */
export function RocketLaunch({ title, onDone }: { title: string; onDone: () => void }) {
  // Kept in a ref so the timer below can be set once. A caller passing an
  // inline arrow — which is the normal thing to do — hands over a new function
  // on every render of the page behind this, and with `onDone` as a dependency
  // each of those would clear the timer and start the flight again.
  const finish = useRef(onDone);
  useEffect(() => {
    finish.current = onDone;
  }, [onDone]);

  useEffect(() => {
    const landed = setTimeout(() => finish.current(), FLIGHT_MS);
    return () => clearTimeout(landed);
  }, []);

  return (
    <div
      // `status` and not `alert`: it is a congratulation, not something that
      // should interrupt whatever a screen reader was in the middle of.
      role="status"
      className="fixed inset-0 z-50 overflow-hidden bg-canvas/95 backdrop-blur-[3px]"
    >
      {/* The pad. The shockwave is what gives the rocket a floor to push off
          — without it the thing reads as sliding rather than launching. */}
      <span
        aria-hidden
        className="absolute top-[74%] left-1/2 size-16 -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary-soft motion-safe:animate-ring-out motion-reduce:hidden"
      />
      {SPARKS.map((fly) => (
        <span
          key={fly}
          aria-hidden
          style={{ '--fly': fly } as React.CSSProperties}
          className="absolute top-[74%] left-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary motion-safe:animate-spark motion-reduce:hidden"
        />
      ))}

      <span
        aria-hidden
        className="absolute top-[74%] left-1/2 flex -translate-x-1/2 -translate-y-1/2 flex-col items-center motion-safe:animate-ascend motion-reduce:hidden"
      >
        {/* Lucide draws the rocket on the diagonal, so it needs turning to
            fly straight up. */}
        <Rocket size={44} strokeWidth={1.5} className="-rotate-45 text-primary" />
        <span className="mt-1 h-[26vh] w-[3px] origin-top rounded-full bg-gradient-to-b from-primary/60 to-transparent motion-safe:animate-trail" />
      </span>

      <div className="absolute inset-x-0 top-[86%] px-6 text-center motion-safe:animate-lift-in">
        <div className="text-[17px] font-semibold tracking-[-0.2px] text-ink">
          Your opening is live
        </div>
        <div className="mt-1 truncate text-[13px] text-ink-muted">
          {title}. Add CVs and we'll start screening.
        </div>
      </div>
    </div>
  );
}
