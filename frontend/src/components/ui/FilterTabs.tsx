import { cn } from '@/lib/cn';

/**
 * A segmented control, not a row of outlined chips.
 *
 * The chips each carried their own border, so four of them side by side read
 * as four buttons that happened to be adjacent rather than as one choice with
 * four settings — and the selected one was distinguished only by a tint. One
 * recessed track with a raised tile in it says "pick one of these" without any
 * text having to.
 */
const SIZES = {
  sm: 'px-3 py-1 text-[12px]',
  md: 'px-3.5 py-1.5 text-[13px]',
} as const;

interface FilterTabsProps<T extends string> {
  options: readonly T[];
  value: T;
  onChange: (value: T) => void;
  size?: keyof typeof SIZES;
  /** Accessible name for the group, e.g. "Filter by status". */
  label: string;
}

export function FilterTabs<T extends string>({
  options,
  value,
  onChange,
  size = 'md',
  label,
}: FilterTabsProps<T>) {
  return (
    <div
      role="group"
      aria-label={label}
      className="flex min-w-0 gap-0.5 self-start overflow-x-auto rounded-control bg-surface-hover p-1"
    >
      {options.map((option) => {
        const isSelected = option === value;
        return (
          <button
            key={option}
            type="button"
            aria-pressed={isSelected}
            onClick={() => onChange(option)}
            className={cn(
              'shrink-0 cursor-pointer rounded-sm whitespace-nowrap transition-colors duration-150 touch:min-h-11',
              SIZES[size],
              isSelected
                ? 'bg-surface font-medium text-ink shadow-xs'
                : 'text-ink-muted hover:text-ink',
            )}
          >
            {option}
          </button>
        );
      })}
    </div>
  );
}
