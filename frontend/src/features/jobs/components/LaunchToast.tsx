import { Rocket } from 'lucide-react';
import { useEffect, useState } from 'react';

/** How long the whole thing is on screen. Long enough to read the line under
 * it, short enough that nobody is waiting for it to go. */
const VISIBLE_MS = 2600;

/** Where each spark is thrown, as a transform. Eight of them, deliberately
 * uneven — evenly spaced sparks read as a loading spinner. */
const SPARKS = [
  'translate(-46px, 26px)',
  'translate(-30px, 44px)',
  'translate(-8px, 52px)',
  'translate(14px, 48px)',
  'translate(34px, 34px)',
  'translate(48px, 14px)',
  'translate(-52px, 6px)',
  'translate(22px, 58px)',
];

/**
 * The opening leaving the pad.
 *
 * **Decoration, and nothing else.** The opening is created by the time this
 * renders — the list behind it already has the row — so every frame of this
 * can be removed and the screen still says the same thing. That is what lets
 * `motion-reduce` turn it into a plain notice, and why nothing waits for it.
 *
 * Worth having anyway: creating the first opening is the moment the product
 * starts being of any use, and a form that silently returns to a list is a
 * product that never once says well done.
 */
export function LaunchToast({ title, onDone }: { title: string; onDone: () => void }) {
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    const fading = setTimeout(() => setLeaving(true), VISIBLE_MS - 300);
    const finished = setTimeout(onDone, VISIBLE_MS);
    return () => {
      clearTimeout(fading);
      clearTimeout(finished);
    };
  }, [onDone]);

  return (
    <div
      // `status` and not `alert`: it is a congratulation, not something that
      // should interrupt whatever a screen reader was in the middle of.
      role="status"
      className={`pointer-events-none fixed inset-x-0 top-6 z-30 flex justify-center px-4 transition-opacity duration-300 ${
        leaving ? 'opacity-0' : 'opacity-100'
      }`}
    >
      <div className="flex items-center gap-3.5 rounded-lg border border-primary-line bg-surface py-3.5 pr-6 pl-5 shadow-lg">
        <span className="relative flex size-9 shrink-0 items-center justify-center">
          {/* The shockwave, which is what gives the rocket a floor to push
              off. Behind it, so it reads as underneath. */}
          <span
            aria-hidden
            className="absolute size-9 rounded-full bg-primary-soft motion-safe:animate-ring-out motion-reduce:hidden"
          />
          {SPARKS.map((fly) => (
            <span
              key={fly}
              aria-hidden
              style={{ '--fly': fly } as React.CSSProperties}
              className="absolute size-1.5 rounded-full bg-primary motion-safe:animate-spark motion-reduce:hidden"
            />
          ))}
          <Rocket
            size={20}
            strokeWidth={1.75}
            aria-hidden
            className="relative text-primary motion-safe:animate-launch"
          />
        </span>
        <div className="min-w-0">
          <div className="text-[14px] font-semibold tracking-[-0.1px] text-ink">
            Your opening is live in the list
          </div>
          <div className="truncate text-[12px] text-ink-muted">
            {title} — add CVs and we'll start screening.
          </div>
        </div>
      </div>
    </div>
  );
}
