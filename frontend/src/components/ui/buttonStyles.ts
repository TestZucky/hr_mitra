import { cn } from '@/lib/cn';

export type ButtonVariant = 'primary' | 'ghost' | 'success';
export type ButtonSize = 'sm' | 'md' | 'lg' | 'icon';

const BASE =
  'inline-flex cursor-pointer items-center rounded-control text-[13px] whitespace-nowrap transition-opacity disabled:cursor-default disabled:opacity-70 touch:min-h-11';

const VARIANTS: Record<ButtonVariant, string> = {
  primary: 'gap-1.5 bg-primary px-3.5 py-[7px] font-medium text-white',
  ghost: 'gap-[5px] border border-line bg-surface px-3 py-1.5 text-ink-muted',
  success:
    'gap-1.5 border border-primary-line bg-primary-tint px-3.5 py-[7px] font-medium text-primary',
};

const SIZES: Record<ButtonSize, string> = {
  sm: 'px-2 py-[3px] text-[12px]',
  md: '',
  lg: 'h-10 w-full justify-center py-0 text-[14px]',
  icon: 'px-2 py-[5px] touch:min-w-11 touch:justify-center',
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
  return cn(BASE, VARIANTS[variant], SIZES[size], fullWidth && 'w-full justify-center', className);
}
