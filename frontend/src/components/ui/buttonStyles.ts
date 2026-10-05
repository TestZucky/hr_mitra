import { cn } from '@/lib/cn';

export type ButtonVariant = 'primary' | 'ghost' | 'quiet' | 'success' | 'danger';
export type ButtonSize = 'sm' | 'md' | 'lg' | 'xl' | 'icon';

/**
 * Every button in the product, as class names.
 *
 * **The states are the point.** What was here before changed opacity on hover
 * and nothing else, which is why the app read as a form rendered by a
 * framework rather than as something built: a control that does not answer a
 * pointer does not feel like a control. Each variant now has its own hover and
 * a pressed state that actually moves, and the focus ring is the one declared
 * in `index.css` so nothing here can forget it.
 */
const BASE =
  'inline-flex cursor-pointer items-center justify-center rounded-control text-[13px] font-medium whitespace-nowrap transition-[background-color,border-color,color,box-shadow,transform] duration-150 ease-out-quint active:translate-y-px disabled:pointer-events-none disabled:opacity-50 touch:min-h-11';

const VARIANTS: Record<ButtonVariant, string> = {
  // The one action a screen is for. Carries a shadow, because the primary
  // button is the only thing on most pages that should look raised.
  primary: 'gap-1.5 bg-primary px-3.5 py-2 text-white shadow-xs hover:bg-primary-hover',
  // A real alternative beside it, Cancel, Try again.
  ghost:
    'gap-[5px] border border-line bg-surface px-3 py-[7px] text-ink-body shadow-xs hover:border-line-strong hover:bg-surface-muted',
  // Neither: something the eye should find only once it is looking for it.
  quiet: 'gap-[5px] px-2.5 py-[7px] text-ink-muted hover:bg-surface-hover hover:text-ink',
  success:
    'gap-1.5 border border-primary-line bg-primary-tint px-3.5 py-2 text-primary hover:bg-primary-soft',
  // Signing out, deleting. Outlined rather than filled: it is a real choice in
  // a dialog, not the thing the dialog is recommending.
  danger:
    'gap-1.5 border border-reject-line bg-reject-tint px-3.5 py-2 text-reject hover:bg-reject-line/40',
};

const SIZES: Record<ButtonSize, string> = {
  sm: 'px-2.5 py-1 text-[12px]',
  md: '',
  lg: 'h-11 w-full py-0 text-[14px]',
  // The site's calls to action, and the button beside one: a fixed height so
  // a bordered ghost and a filled primary stand exactly level.
  xl: 'h-12 px-6 py-0 text-[15px] font-semibold tracking-[-0.2px]',
  icon: 'px-2 py-2 touch:min-w-11',
};

interface ButtonStyleOptions {
  variant?: ButtonVariant;
  size?: ButtonSize;
  fullWidth?: boolean;
  className?: string;
}

/** Class names for anything that should look like a button (`<button>`, `<Link>`, …). */
export function buttonStyles({
  variant = 'primary',
  size = 'md',
  fullWidth = false,
  className,
}: ButtonStyleOptions = {}): string {
  return cn(BASE, VARIANTS[variant], SIZES[size], fullWidth && 'w-full', className);
}
