import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';

interface SectionHeadingProps {
  /** Omitted where the heading is loud enough on its own. */
  label?: string;
  title: ReactNode;
  lead?: string;
  center?: boolean;
  className?: string;
}

/**
 * The opening every landing section shares: an optional eyebrow, a heading
 * and an optional line of lead copy. One component so the rhythm between them
 * is set once rather than re-tuned per section.
 *
 * `title` takes a node so a section can pass the line break the design asks
 * for. Those breaks are `hidden md:inline`: tuned for a wide column, they
 * strand a word on its own line at phone width.
 */
export function SectionHeading({ label, title, lead, center, className }: SectionHeadingProps) {
  return (
    <div className={cn(center && 'text-center', className)}>
      {label && (
        <div className="mb-4 text-[11px] font-semibold tracking-[1px] text-primary uppercase">
          {label}
        </div>
      )}
      <h2 className="text-[28px] leading-[1.18] font-bold tracking-[-1.2px] text-balance text-ink-strong md:text-[36px]">
        {title}
      </h2>
      {lead && (
        <p
          className={cn(
            'mt-4 max-w-[520px] text-[16px] leading-[1.65] text-ink-muted',
            center && 'mx-auto',
          )}
        >
          {lead}
        </p>
      )}
    </div>
  );
}
