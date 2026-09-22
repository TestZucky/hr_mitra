import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';
import { useInView } from '@/lib/useInView';

/**
 * Where the element comes in from. `left` and `right` only move sideways from
 * `lg` up: a full-width card on a phone has nowhere to slide from without
 * pushing the page wider, so there it rises like everything else.
 */
type RevealFrom = 'bottom' | 'left' | 'right';

const START: Record<RevealFrom, string> = {
  bottom: 'translate-y-3.5',
  left: 'translate-y-3.5 lg:translate-y-0 lg:-translate-x-6',
  right: 'translate-y-3.5 lg:translate-y-0 lg:translate-x-6',
};

interface RevealProps {
  children: ReactNode;
  /**
   * Milliseconds to hold before this element starts. Used to stagger a row of
   * cards: a cascade reads as one considered movement, where the same cards
   * arriving together read as the page finishing loading.
   */
  delay?: number;
  from?: RevealFrom;
  className?: string;
}

/**
 * Fades and lifts its children into place the first time they scroll into view.
 *
 * The curve is the whole effect. `--ease-reveal` is an expo-out: almost all of
 * the distance is covered immediately and the last few pixels take the rest of
 * the 700ms, which is what makes the movement settle instead of stop.
 *
 * `motion-reduce:` is not decoration here. Someone who has asked their system
 * for less motion gets the finished state on first paint: no transition, no
 * offset, so the section is never mid-animation for them.
 */
export function Reveal({ children, delay = 0, from = 'bottom', className }: RevealProps) {
  const { ref, inView } = useInView<HTMLDivElement>();

  return (
    <div
      ref={ref}
      style={{ transitionDelay: `${delay}ms` }}
      className={cn(
        'opacity-0 transition-[opacity,translate] duration-700 ease-reveal',
        START[from],
        inView && 'translate-x-0 translate-y-0 opacity-100 lg:translate-x-0 lg:translate-y-0',
        'motion-reduce:translate-x-0 motion-reduce:translate-y-0 motion-reduce:opacity-100 motion-reduce:transition-none',
        className,
      )}
    >
      {children}
    </div>
  );
}
