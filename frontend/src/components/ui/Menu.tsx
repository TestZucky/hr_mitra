import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { cn } from '@/lib/cn';

interface MenuProps {
  /** The control that opens it. Gets the button semantics and the wiring. */
  trigger: (props: {
    ref: React.Ref<HTMLButtonElement>;
    onClick: () => void;
    'aria-expanded': boolean;
    'aria-haspopup': 'menu';
    'aria-controls': string;
  }) => ReactNode;
  children: (close: () => void) => ReactNode;
  /** Which corner it grows from. */
  align?: 'above-left' | 'below-right';
  className?: string;
}

/**
 * A small popup menu, anchored to the control that opened it.
 *
 * Not a `<dialog>`: this has no backdrop and must not make the page inert —
 * it is a handful of links, and clicking anywhere else should simply close it
 * and do whatever was clicked. Esc closes it and focus goes back to the
 * trigger, because a menu you can open with the keyboard and not leave is
 * worse than no menu.
 */
export function Menu({ trigger, children, align = 'above-left', className }: MenuProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const menuId = useId();

  const close = () => setOpen(false);

  useEffect(() => {
    if (!open) return;

    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node;
      if (menuRef.current?.contains(target) || triggerRef.current?.contains(target)) return;
      setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setOpen(false);
      // Back to where it was opened from, so the keyboard does not end up at
      // the top of the document.
      triggerRef.current?.focus();
    };

    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  return (
    <div className={cn('relative', className)}>
      {trigger({
        ref: triggerRef,
        onClick: () => setOpen((shown) => !shown),
        'aria-expanded': open,
        'aria-haspopup': 'menu',
        'aria-controls': menuId,
      })}
      {open && (
        <div
          ref={menuRef}
          id={menuId}
          role="menu"
          className={cn(
            'absolute z-20 min-w-[200px] rounded-md border border-line/70 bg-surface p-1 shadow-lg',
            'motion-safe:animate-lift-in',
            align === 'above-left' ? 'bottom-full left-0 mb-2' : 'top-full right-0 mt-2',
          )}
        >
          {children(close)}
        </div>
      )}
    </div>
  );
}

export const MENU_ITEM =
  'flex w-full cursor-pointer items-center gap-2.5 rounded-sm px-2.5 py-2 text-left text-[13px] text-ink-body transition-colors hover:bg-surface-hover touch:py-3';

/** A rule between groups of items — settings above, signing out below. */
export function MenuSeparator() {
  return <div role="separator" className="my-1 h-px bg-line-soft" />;
}
