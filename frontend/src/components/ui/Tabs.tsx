import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';

/**
 * Underlined tabs across the top of a page's sections.
 *
 * Not `FilterTabs`: that narrows one list, and these swap which section of the
 * page is showing, so they look like navigation rather than like a control.
 * The panel is the caller's — render the one for `value` under this.
 */
export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
  label,
  className,
}: {
  tabs: { value: T; label: ReactNode }[];
  value: T;
  onChange: (value: T) => void;
  /** Accessible name for the tab list. */
  label: string;
  className?: string;
}) {
  return (
    <div
      role="tablist"
      aria-label={label}
      className={cn('flex gap-5 overflow-x-auto border-b border-line', className)}
    >
      {tabs.map((tab) => {
        const selected = tab.value === value;
        return (
          <button
            key={tab.value}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChange(tab.value)}
            className={cn(
              '-mb-px shrink-0 cursor-pointer border-b-2 pt-1 pb-2.5 text-[13px] font-medium whitespace-nowrap transition-colors touch:min-h-11',
              selected
                ? 'border-primary text-primary'
                : 'border-transparent text-ink-muted hover:text-ink',
            )}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}
