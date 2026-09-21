import { cn } from '@/lib/cn';

const SIZES = {
  sm: 'px-[11px] text-[12px]',
  md: 'px-3 text-[13px]',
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
    <div role="group" aria-label={label} className="flex min-w-0 gap-1 overflow-x-auto">
      {options.map((option) => {
        const isSelected = option === value;
        return (
          <button
            key={option}
            type="button"
            aria-pressed={isSelected}
            onClick={() => onChange(option)}
            className={cn(
              'shrink-0 cursor-pointer rounded-sm border py-[5px] whitespace-nowrap touch:min-h-11 touch:min-w-11',
              SIZES[size],
              isSelected
                ? 'border-primary bg-primary-tint font-medium text-primary'
                : 'border-line bg-surface text-ink-muted',
            )}
          >
            {option}
          </button>
        );
      })}
    </div>
  );
}
