import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  subtitle: string;
  /** What to do about it. An empty screen with nothing to press is a dead end. */
  action?: ReactNode;
  /** For the first-run case, which is not a hole in a list but the start of
   * the product — it gets the room and the weight to say so. */
  size?: 'sm' | 'lg';
  className?: string;
}

export function EmptyState({
  icon: Icon,
  title,
  subtitle,
  action,
  size = 'sm',
  className,
}: EmptyStateProps) {
  const large = size === 'lg';

  return (
    <div
      className={cn(
        'px-6 text-center motion-safe:animate-lift-in',
        large ? 'py-16' : 'py-14',
        className,
      )}
    >
      <span
        className={cn(
          'mx-auto mb-5 flex items-center justify-center rounded-full',
          large
            ? 'size-16 bg-primary-tint text-primary'
            : 'size-12 bg-surface-hover text-ink-subtle',
        )}
      >
        <Icon size={large ? 28 : 20} strokeWidth={1.5} aria-hidden />
      </span>
      <div
        className={cn(
          'font-semibold tracking-[-0.2px] text-ink',
          large ? 'text-[19px]' : 'text-[15px]',
        )}
      >
        {title}
      </div>
      <p
        className={cn(
          'mx-auto mt-1.5 text-[13px] leading-[1.65] text-ink-muted',
          large ? 'max-w-[400px]' : 'max-w-[340px]',
        )}
      >
        {subtitle}
      </p>
      {action && <div className="mt-6 flex justify-center">{action}</div>}
    </div>
  );
}
