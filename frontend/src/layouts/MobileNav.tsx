import { Menu, X } from 'lucide-react';
import { useState } from 'react';
import { BrandMark } from '@/components/ui/BrandMark';
import { Dialog } from '@/components/ui/Dialog';
import { cn } from '@/lib/cn';
import { Sidebar } from './Sidebar';

const ICON_BUTTON =
  'flex size-11 cursor-pointer items-center justify-center text-ink-muted transition-colors hover:text-ink';

/** Below `lg` the sidebar collapses into a top bar whose menu button opens it as a drawer. */
export function MobileNav() {
  const [isOpen, setIsOpen] = useState(false);
  const close = () => setIsOpen(false);

  return (
    <>
      <header className="sticky top-0 z-10 flex h-14 items-center gap-1 border-b border-line/70 bg-surface-sunken px-2">
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          aria-label="Open menu"
          aria-haspopup="dialog"
          className={ICON_BUTTON}
        >
          <Menu size={20} strokeWidth={1.75} />
        </button>
        <BrandMark />
      </header>

      <Dialog
        open={isOpen}
        onClose={close}
        aria-label="Menu"
        className="h-dvh w-[232px] border-r border-line/70 shadow-lg"
      >
        <Sidebar onNavigate={close} className="h-full" />
        <button
          type="button"
          onClick={close}
          aria-label="Close menu"
          className={cn(ICON_BUTTON, 'absolute top-2.5 right-1')}
        >
          <X size={18} strokeWidth={1.75} />
        </button>
      </Dialog>
    </>
  );
}
