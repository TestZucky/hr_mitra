import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';

interface CtaButtonProps {
  label?: string;
  className?: string;
}

/**
 * The page's call to action, written once so every instance of it says the
 * same thing in the same voice.
 *
 * `isolate` plus a negative z-index is what lets the light cross it: the sweep
 * paints above the button's own background and below its label, so the words
 * stay at full contrast while the highlight passes underneath them.
 */
export function CtaButton({ label = 'Screen smarter. Hire faster.', className }: CtaButtonProps) {
  return (
    <Link
      to={paths.signup}
      className={cn(
        buttonStyles(),
        'relative isolate overflow-hidden px-6 py-3 text-[15px] font-semibold tracking-[-0.2px]',
        'shadow-[0_14px_34px_-14px_rgba(26,107,74,0.65)] transition-[box-shadow,translate] duration-300 ease-out',
        'hover:-translate-y-px hover:shadow-[0_18px_40px_-14px_rgba(26,107,74,0.75)]',
        'motion-reduce:transition-none motion-reduce:hover:translate-y-0',
        className,
      )}
    >
      <span
        aria-hidden
        className="absolute inset-y-0 left-0 -z-10 w-1/4 animate-sheen bg-white/30 blur-[8px] motion-reduce:hidden"
      />
      {label}
      <ArrowRight size={16} strokeWidth={2} className="shrink-0" />
    </Link>
  );
}
