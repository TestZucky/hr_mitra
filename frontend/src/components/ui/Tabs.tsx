import { useEffect, useRef, useState, type ReactNode } from 'react';
import { cn } from '@/lib/cn';

/**
 * Underlined tabs across the top of a page's sections.
 *
 * Not `FilterTabs`: that narrows one list, and these swap which section of the
 * page is showing, so they look like navigation rather than like a control.
 * The panel is the caller's, render the one for `value` under this.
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
  const { ref, more } = useMoreToScroll<HTMLDivElement>();

  return (
    <div
      ref={ref}
      role="tablist"
      aria-label={label}
      className={cn(
        'flex gap-5 overflow-x-auto border-b border-line',
        // A row wider than the screen fades out where it continues, so a tab
        // past the edge reads as "more this way" rather than as not there.
        more.right && !more.left && '[mask-image:linear-gradient(to_right,black_80%,transparent)]',
        more.left && !more.right && '[mask-image:linear-gradient(to_left,black_80%,transparent)]',
        more.left &&
          more.right &&
          '[mask-image:linear-gradient(to_right,transparent,black_15%,black_85%,transparent)]',
        className,
      )}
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

/** Whether a scrolling row has more beyond its left and right edges, kept up
 * to date as it scrolls and resizes. Both false where nothing overflows, which
 * is a desktop's tab row. */
function useMoreToScroll<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [more, setMore] = useState({ left: false, right: false });

  useEffect(() => {
    const row = ref.current;
    if (!row || typeof ResizeObserver === 'undefined') return;
    const measure = () => {
      const left = row.scrollLeft > 1;
      const right = row.scrollLeft + row.clientWidth < row.scrollWidth - 1;
      setMore((was) => (was.left === left && was.right === right ? was : { left, right }));
    };
    const observer = new ResizeObserver(measure);
    observer.observe(row);
    row.addEventListener('scroll', measure, { passive: true });
    return () => {
      observer.disconnect();
      row.removeEventListener('scroll', measure);
    };
  }, []);

  return { ref, more };
}
