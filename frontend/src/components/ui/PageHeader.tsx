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
        'mb-6 flex items-center justify-between gap-3 max-sm:flex-col max-sm:items-stretch',
        className,
      )}
    >
      <div className="flex min-w-0 items-center gap-3">
        {backTo && <BackButton to={backTo} />}
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.5px] text-ink">{title}</h1>
          {subtitle && <p className="mt-1 text-[13px] text-ink-muted">{subtitle}</p>}
        </div>
      </div>
      {action}
    </header>
  );
}
