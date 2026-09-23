import type { HTMLAttributes, KeyboardEvent, ReactNode, TdHTMLAttributes } from 'react';
import { cn } from '@/lib/cn';
import { Card } from './Card';

interface TableProps {
  /** Column captions; use an empty string for an unlabelled column. */
  headers: readonly string[];
  children: ReactNode;
}

/**
 * A regular table from `md` up. Below that each row stacks into a card: cells
 * with a `label` become caption/value pairs, cells without one (the row's
 * title, its actions) span the card.
 */
export function Table({ headers, children }: TableProps) {
  return (
    <Card className="overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full border-collapse max-md:block">
          <thead className="max-md:sr-only">
            <tr className="bg-surface-muted/70">
              {headers.map((header, index) => (
                <th
                  key={header || `column-${index}`}
                  scope="col"
                  className="border-b border-line-soft px-5 py-3 text-left text-[11px] font-semibold tracking-[0.4px] whitespace-nowrap text-ink-muted uppercase"
                >
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="max-md:block">{children}</tbody>
        </table>
      </div>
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
        'h-14 border-t border-line-soft first:border-t-0',
        'max-md:relative max-md:block max-md:h-auto max-md:px-5 max-md:py-4',
        onActivate && 'cursor-pointer transition-colors duration-150 hover:bg-surface-muted',
        selected && 'bg-surface-muted',
        className,
      )}
      {...(onActivate && { tabIndex: 0, onClick: onActivate, onKeyDown: handleKeyDown })}
      {...props}
    />
  );
}

const STACKED_CELL = 'max-md:block max-md:px-0 max-md:py-0.5';
const STACKED_LABELLED_CELL =
  'max-md:data-label:flex max-md:data-label:items-center max-md:data-label:justify-between max-md:data-label:gap-4 max-md:data-label:before:shrink-0 max-md:data-label:before:text-[12px] max-md:data-label:before:font-normal max-md:data-label:before:text-ink-muted max-md:data-label:before:content-[attr(data-label)]';

interface TableCellProps extends TdHTMLAttributes<HTMLTableCellElement> {
  /** Column caption shown beside the value when rows stack into cards. */
  label?: string;
}

export function TableCell({ label, className, ...props }: TableCellProps) {
  return (
    <td
      data-label={label}
      className={cn(
        'px-5 align-middle text-[13.5px] text-ink',
        STACKED_CELL,
        STACKED_LABELLED_CELL,
        className,
      )}
      {...props}
    />
  );
}

/** Full-width row for empty states and messages. */
export function TableMessageRow({ colSpan, children }: { colSpan: number; children: ReactNode }) {
  return (
    <tr className="max-md:block">
      <td colSpan={colSpan} className="max-md:block">
        {children}
      </td>
    </tr>
  );
}
