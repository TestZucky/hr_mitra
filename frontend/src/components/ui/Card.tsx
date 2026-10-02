import type { ComponentProps, HTMLAttributes } from 'react';
import { cn } from '@/lib/cn';

/**
 * A raised sheet on the canvas.
 *
 * **Elevation first, border second.** The border used to do all of the
 * separating on its own, which made a page of cards read as a page of boxes
 * ruled onto one flat sheet. The shadow is what says this is a thing lying on
 * the page; the line only finishes its edge, which is why it is the soft one.
 */
// `ComponentProps`, so a card can take a `ref` (React 19 passes it as a prop).
export function Card({ className, ...props }: ComponentProps<'div'>) {
  return (
    <div
      className={cn('rounded-md border border-line/70 bg-surface shadow-sm', className)}
      {...props}
    />
  );
}

/** Title strip at the top of a card, separated from the body by a rule. */
export function CardHeader({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        'border-b border-line-soft px-5 py-4 text-[14px] leading-[22px] font-semibold tracking-[-0.1px] text-ink',
        className,
      )}
      {...props}
    />
  );
}
