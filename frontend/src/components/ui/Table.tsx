import type { HTMLAttributes, KeyboardEvent, ReactNode, TdHTMLAttributes } from 'react';
import { cn } from '@/lib/cn';
import { Card } from './Card';

interface TableProps {
  /** Column captions; use an empty string for an unlabelled column. */
  headers: readonly string[];
  children: ReactNode;
}

export function Table({ headers, children }: TableProps) {
  return (
    <Card className="overflow-hidden">
      <table className="w-full border-collapse">
        <thead>
          <tr className="bg-surface-muted">
            {headers.map((header, index) => (
              <th
                key={header || `column-${index}`}
                scope="col"
                className="border-b border-line px-4 py-[9px] text-left text-[12px] font-medium whitespace-nowrap text-ink-muted"
              >
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </Card>
  );
}

interface TableRowProps extends HTMLAttributes<HTMLTableRowElement> {
  selected?: boolean;
  /** Makes the whole row clickable and keyboard-activatable. */
  onActivate?: () => void;
}

export function TableRow({ selected, onActivate, className, ...props }: TableRowProps) {
  const handleKeyDown = (event: KeyboardEvent<HTMLTableRowElement>) => {
    if (event.target !== event.currentTarget) return;
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onActivate?.();
    }
  };

  return (
    <tr
      className={cn(
        'h-11 border-t border-line first:border-t-0',
        onActivate && 'cursor-pointer transition-colors hover:bg-surface-muted',
        selected && 'bg-surface-muted',
        className,
      )}
      {...(onActivate && { tabIndex: 0, onClick: onActivate, onKeyDown: handleKeyDown })}
      {...props}
    />
  );
}

export function TableCell({ className, ...props }: TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn('px-4 align-middle text-[13px] text-ink', className)} {...props} />;
}

/** Full-width row for empty states and messages. */
export function TableMessageRow({ colSpan, children }: { colSpan: number; children: ReactNode }) {
  return (
    <tr>
      <td colSpan={colSpan}>{children}</td>
    </tr>
  );
}
