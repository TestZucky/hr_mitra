import { cn } from '@/lib/cn';

const SIZES = {
  sm: {
    root: 'gap-2',
    logo: 'size-7 rounded-md text-[13px]',
    name: 'text-[15px] tracking-[-0.3px]',
  },
  lg: {
    root: 'gap-2.5',
    logo: 'size-[34px] rounded-[7px] text-[16px]',
    name: 'text-[18px] tracking-[-0.4px]',
  },
} as const;

interface BrandMarkProps {
  size?: keyof typeof SIZES;
  className?: string;
}

export function BrandMark({ size = 'sm', className }: BrandMarkProps) {
  const styles = SIZES[size];

  return (
    <div className={cn('flex items-center', styles.root, className)}>
      <div className={cn('flex items-center justify-center bg-primary', styles.logo)}>
        <span className="font-bold tracking-[-0.5px] text-white">H</span>
      </div>
      <span className={cn('font-semibold text-ink', styles.name)}>HR Mitra</span>
    </div>
  );
}
