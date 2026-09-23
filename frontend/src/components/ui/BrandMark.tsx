import { isDevEnvironment } from '@/lib/env';
import { cn } from '@/lib/cn';

const SIZES = {
  sm: {
    root: 'gap-2',
    logo: 'size-7 rounded-control text-[13px]',
    name: 'text-[15px] tracking-[-0.3px]',
  },
  lg: {
    root: 'gap-2.5',
    logo: 'size-9 rounded-control text-[17px]',
    name: 'text-[18px] tracking-[-0.4px]',
  },
} as const;

interface BrandMarkProps {
  size?: keyof typeof SIZES;
  /** Extra classes for the product name. The top bar hides it below `sm`,
   * where the row has to hold two nav items and an account as well and the
   * logo says the same thing in a quarter of the width. */
  nameClassName?: string;
  className?: string;
}

export function BrandMark({ size = 'sm', nameClassName, className }: BrandMarkProps) {
  const styles = SIZES[size];

  return (
    <div className={cn('flex items-center', styles.root, className)}>
      <div className={cn('flex items-center justify-center bg-primary shadow-xs', styles.logo)}>
        <span className="font-bold tracking-[-0.5px] text-white">H</span>
      </div>
      <span className={cn('font-semibold text-ink', styles.name, nameClassName)}>HR Mitra</span>
      {/*
        Attached to the product name rather than to one screen, so it reaches
        the sidebar, the mobile top bar and the login page at once and no new
        surface can forget it. `isDevEnvironment` is a build-time constant, so
        a production bundle does not contain this markup at all.
      */}
      {isDevEnvironment && (
        <span className="rounded-sm bg-review-tint px-1.5 py-0.5 text-[11px] font-semibold tracking-[0.4px] text-review">
          DEV
        </span>
      )}
    </div>
  );
}
