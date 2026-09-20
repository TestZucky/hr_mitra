import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';

interface LabeledValueProps {
  label: string;
  children: ReactNode;
  className?: string;
}

/** Small uppercase caption above a value. Must be rendered inside a `<dl>`. */
export function LabeledValue({ label, children, className }: LabeledValueProps) {
  return (
    <div>
      <dt className="text-[11px] tracking-[0.4px] text-ink-subtle uppercase">{label}</dt>
      <dd className={cn('mt-0.5 text-[13px] font-medium text-ink', className)}>{children}</dd>
    </div>
  );
}
