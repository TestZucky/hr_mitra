import type { HTMLAttributes } from 'react';
import { cn } from '@/lib/cn';

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn('rounded-md border border-line bg-surface', className)} {...props} />;
}

/** Title strip at the top of a card, separated from the body by a rule. */
export function CardHeader({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        'border-b border-line px-5 py-3.5 text-[13px] leading-[21px] font-medium text-ink',
        className,
      )}
      {...props}
    />
  );
}
