import type { ReactNode } from 'react';
import { Card } from '@/components/ui/Card';

interface StatTileProps {
  label: string;
  value: number;
  /** The breakdown under the number, in words. */
  detail?: ReactNode;
}

/** One headline count and what it is made of. */
export function StatTile({ label, value, detail }: StatTileProps) {
  return (
    <Card className="px-5 py-4">
      <div className="text-[12.5px] font-medium text-ink-muted">{label}</div>
      <div className="mt-1 text-[28px] leading-[1.15] font-semibold tracking-[-0.6px] text-ink">
        {value.toLocaleString('en-IN')}
      </div>
      {detail && <div className="mt-1.5 text-[12.5px] leading-[1.55] text-ink-muted">{detail}</div>}
    </Card>
  );
}
