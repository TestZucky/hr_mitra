import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';
import { BackButton } from './BackButton';

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  /** When set, renders a back arrow linking to this path. */
  backTo?: string;
  /** Right-aligned slot, typically the page's primary action. */
  action?: ReactNode;
  className?: string;
}

export function PageHeader({ title, subtitle, backTo, action, className }: PageHeaderProps) {
  return (
    <header
      className={cn(
        'mb-7 flex items-start justify-between gap-4 max-sm:flex-col max-sm:items-stretch',
        className,
      )}
    >
      <div className="flex min-w-0 items-start gap-3">
        {backTo && <BackButton to={backTo} className="mt-0.5" />}
        <div className="min-w-0">
          <h1 className="text-[26px] leading-[1.2] font-semibold tracking-[-0.6px] text-ink">
            {title}
          </h1>
          {subtitle && (
            <p className="mt-1.5 max-w-[56ch] text-[13px] leading-[1.6] text-ink-muted">
              {subtitle}
            </p>
          )}
        </div>
      </div>
      {action && <div className="shrink-0 max-sm:contents">{action}</div>}
    </header>
  );
}
