import type { CSSProperties } from 'react';

/**
 * Two drifting pools of brand light, a grid that fades out before it reaches
 * any edge, and a few sheets of paper floating behind the copy.
 *
 * All of it is `aria-hidden` and none of it is interactive: the hero's meaning
 * is entirely in the words on top. It is also the only thing on the page that
 * moves without being asked to, which is why the moving layers are wrapped in
 * `motion-reduce:hidden` rather than merely stopped — a frozen gradient mesh
 * is scenery the reader did not ask for either. The grid stays: it never
 * moved.
 */
const GRID: CSSProperties = {
  backgroundImage: [
    'linear-gradient(to right, var(--color-line-soft) 1px, transparent 1px)',
    'linear-gradient(to bottom, var(--color-line-soft) 1px, transparent 1px)',
  ].join(','),
  backgroundSize: '60px 60px',
  maskImage: 'radial-gradient(ellipse 75% 60% at 50% 42%, #000 20%, transparent 100%)',
};

/** Paper: where each sheet sits, how far it leans, and when its rise starts. */
const SHEETS = [
  { className: 'top-[18%] left-[4%] w-24', tilt: '-8deg', delay: '0s' },
  { className: 'top-[24%] right-[5%] w-20', tilt: '7deg', delay: '1.6s' },
  { className: 'bottom-[16%] left-[11%] w-20', tilt: '5deg', delay: '3.1s' },
  { className: 'right-[9%] bottom-[20%] w-24', tilt: '-6deg', delay: '4.4s' },
];

export function HeroBackdrop() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
      <div className="absolute inset-0" style={GRID} />

      <div className="absolute inset-0 motion-reduce:hidden">
        <div className="absolute -top-40 left-1/2 size-[680px] -translate-x-[70%] animate-drift rounded-full bg-primary-tint blur-[110px]" />
        <div className="absolute -bottom-52 left-1/2 size-[560px] -translate-x-[10%] animate-drift-slow rounded-full bg-primary-soft/70 blur-[130px]" />

        {/* Hidden until there is room: on a phone the copy fills the screen,
            and paper behind type is noise rather than atmosphere. */}
        <div className="absolute inset-0 hidden lg:block">
          {SHEETS.map((sheet) => (
            <div
              key={sheet.className}
              style={{ '--tilt': sheet.tilt, animationDelay: sheet.delay } as CSSProperties}
              className={`absolute animate-float space-y-1.5 rounded-lg border border-line bg-surface/70 p-2.5 shadow-[0_18px_40px_-28px_rgba(10,10,8,0.5)] backdrop-blur-[2px] ${sheet.className}`}
            >
              <div className="h-1 w-2/3 rounded-full bg-line-strong" />
              <div className="h-1 w-full rounded-full bg-line" />
              <div className="h-1 w-4/5 rounded-full bg-line" />
              <div className="h-1 w-1/2 rounded-full bg-line" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
