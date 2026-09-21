import { Check } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { ScreeningStatus } from '@/types';

type Decision = Exclude<ScreeningStatus, 'Pending'>;

const DECISIONS: { value: Decision; hint: string; selectedStyle: string }[] = [
  {
    value: 'PASS',
    hint: 'Move to phone screen',
    selectedStyle: 'border-pass-line bg-pass-tint text-pass',
  },
  {
    value: 'REVIEW',
    hint: 'Needs HR review',
    selectedStyle: 'border-review-line bg-review-tint text-review',
  },
  {
    value: 'REJECT',
    hint: 'Not proceeding',
    selectedStyle: 'border-reject-line bg-reject-tint text-reject',
  },
];

interface DecisionPanelProps {
  status: ScreeningStatus;
  onChange: (status: Decision) => void;
}

export function DecisionPanel({ status, onChange }: DecisionPanelProps) {
  return (
    <Card className="mb-4 p-5">
      <h2 className="mb-3.5 text-[13px] font-medium text-ink">HR Decision</h2>
      <div className="flex flex-col gap-2">
        {DECISIONS.map(({ value, hint, selectedStyle }) => {
          const isSelected = status === value;
          return (
            <button
              key={value}
              type="button"
              aria-pressed={isSelected}
              onClick={() => onChange(value)}
              className={cn(
                'flex cursor-pointer items-center gap-2 rounded-control border px-3.5 py-[9px] text-left text-[13px] transition-colors touch:min-h-11',
                isSelected
                  ? cn('font-semibold', selectedStyle)
                  : 'border-line bg-surface text-ink-muted',
              )}
            >
              {isSelected && <Check size={13} strokeWidth={2.5} />}
              {value}
              <span className="ml-auto text-[12px] opacity-70">{hint}</span>
            </button>
          );
        })}
      </div>
    </Card>
  );
}
