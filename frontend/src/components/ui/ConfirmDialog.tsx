import type { LucideIcon } from 'lucide-react';
import { useEffect, useId, useRef, type ReactNode } from 'react';
import { Button } from './Button';
import { Dialog } from './Dialog';
import { cn } from '@/lib/cn';
import type { ButtonVariant } from './buttonStyles';

/** One short consequence, with an icon that says what it is about. */
export interface ConfirmPoint {
  icon: LucideIcon;
  text: ReactNode;
}

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  /** One short line under the title. Not a restatement of it. */
  lead?: ReactNode;
  /** What happens, a few words each (2026-10-02): every confirmation reads
   * the same way, title, a line, then the points, quick to scan. */
  points?: ConfirmPoint[];
  /** Anything else, under the points: a link, a note. */
  children?: ReactNode;
  /** What the confirming button says, a verb, never "OK". */
  confirmLabel: string;
  confirmVariant?: ButtonVariant;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

/**
 * "Are you sure?", for the things that are not undoable in one click.
 *
 * **Signing out is one of them**, which is not obvious until it happens to
 * you: the control is a small icon in the corner of the sidebar, next to the
 * account it belongs to, and pressing it by accident ends the session and
 * loses whatever was half-typed on the screen. Getting back costs an email, a
 * password and, now, a confirmed address.
 *
 * **Short, in one shape** (2026-10-02): a question for a title, at most one
 * line, then a few icon points of a few words each. Paragraphs were not read.
 *
 * Focus lands on Cancel rather than on the confirming button. A dialog that
 * opens with the destructive action focused turns "Enter" pressed a moment too
 * late into the thing it was trying to prevent.
 */
export function ConfirmDialog({
  open,
  title,
  lead,
  points = [],
  children,
  confirmLabel,
  confirmVariant = 'danger',
  busy = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  // Per instance: the sidebar's sign-out dialog is mounted on every screen, so a
  // page with a second one had two elements carrying the same id and two
  // dialogs labelled by whichever came first.
  const titleId = useId();

  useEffect(() => {
    if (open) cancelRef.current?.focus();
  }, [open]);

  return (
    <Dialog
      open={open}
      onClose={onCancel}
      aria-labelledby={titleId}
      className="top-1/2 left-1/2 w-[min(420px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 rounded-md border border-line/70 bg-surface p-6 shadow-lg"
    >
      <h2 id={titleId} className="text-[16px] font-semibold tracking-[-0.2px] text-ink">
        {title}
      </h2>
      <div className="mt-2 text-[13px] leading-[1.6] text-ink-muted">
        {lead && <p>{lead}</p>}
        {points.length > 0 && (
          <ul className={cn('flex flex-col gap-2', lead && 'mt-3')}>
            {points.map(({ icon: Icon, text }, index) => (
              <li key={index} className="flex items-start gap-2.5 text-ink-body">
                <Icon
                  size={15}
                  strokeWidth={2}
                  aria-hidden
                  className={cn(
                    'mt-[3px] shrink-0',
                    confirmVariant === 'danger' ? 'text-reject' : 'text-primary',
                  )}
                />
                <span>{text}</span>
              </li>
            ))}
          </ul>
        )}
        {children && <div className={cn((lead || points.length > 0) && 'mt-3')}>{children}</div>}
      </div>
      <div className="mt-6 flex justify-end gap-2.5 max-sm:flex-col-reverse">
        <Button ref={cancelRef} variant="ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <Button variant={confirmVariant} onClick={onConfirm} disabled={busy}>
          {confirmLabel}
        </Button>
      </div>
    </Dialog>
  );
}
