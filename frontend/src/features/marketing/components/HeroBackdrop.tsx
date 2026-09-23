import type { CSSProperties } from 'react';

/**
 * Two drifting pools of brand light, and a grid that fades out before it
 * reaches any edge.
 *
 * **The four floating sheets of paper are gone.** They were decoration that
 * drew the eye away from the one thing the hero is for — the sentence and the
 * button — and on a wide screen they framed the product shot with clutter it
 * did not need.
 *
 * All of this is `aria-hidden` and none of it is interactive: the hero's
 * meaning is entirely in the words on top. It is also the only thing on the
 * page that moves without being asked to, which is why the moving layers are
 * wrapped in `motion-reduce:hidden` rather than merely stopped — a frozen
 * gradient mesh is scenery the reader did not ask for either. The grid stays:
 * it never moved.
 */
const GRID: CSSProperties = {
  backgroundImage: [
    'linear-gradient(to right, var(--color-line-soft) 1px, transparent 1px)',
    'linear-gradient(to bottom, var(--color-line-soft) 1px, transparent 1px)',
  ].join(','),
  backgroundSize: '60px 60px',
  maskImage: 'radial-gradient(ellipse 75% 60% at 50% 42%, #000 20%, transparent 100%)',
};

export function HeroBackdrop() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
      <div className="absolute inset-0" style={GRID} />

      <div className="absolute inset-0 motion-reduce:hidden">
        <div className="absolute -top-40 left-1/2 size-[680px] -translate-x-[70%] animate-drift rounded-full bg-primary-tint blur-[110px]" />
        <div className="absolute -bottom-52 left-1/2 size-[560px] -translate-x-[10%] animate-drift-slow rounded-full bg-primary-soft/70 blur-[130px]" />
      </div>
    </div>
  );
}
