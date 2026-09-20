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
    <div role="group" aria-label={label} className="flex gap-1">
      {options.map((option) => {
        const isSelected = option === value;
        return (
          <button
            key={option}
            type="button"
            aria-pressed={isSelected}
            onClick={() => onChange(option)}
            className={cn(
              'cursor-pointer rounded-sm border py-[5px]',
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
