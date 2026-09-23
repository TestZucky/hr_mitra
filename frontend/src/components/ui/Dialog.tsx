import { useEffect, useRef, type DialogHTMLAttributes, type MouseEvent } from 'react';
import { cn } from '@/lib/cn';

interface DialogProps extends Omit<DialogHTMLAttributes<HTMLDialogElement>, 'open' | 'onClose'> {
  open: boolean;
  /** Called when the user dismisses the dialog: Esc, backdrop click or a close control. */
  onClose: () => void;
}

/**
 * Modal surface built on the native `<dialog>`, so the browser provides the
 * focus trap, Esc to close, an inert page behind it and focus return to the
 * trigger. Size and position come from `className` (drawer, full-screen sheet).
 */
export function Dialog({ open, onClose, className, children, ...props }: DialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  // A click on the backdrop targets the dialog element itself, never its content.
  const handleClick = (event: MouseEvent<HTMLDialogElement>) => {
    if (event.target === event.currentTarget) onClose();
  };

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      onClick={handleClick}
      className={cn(
        'm-0 max-h-none max-w-none bg-canvas text-ink',
        'backdrop:bg-ink/30 backdrop:backdrop-blur-[2px]',
        'motion-safe:open:animate-lift-in',
        className,
      )}
      {...props}
    >
      {children}
    </dialog>
  );
}
