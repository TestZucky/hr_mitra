import { cn } from '@/lib/cn';
import { getInitials } from '@/lib/format';

const BACKGROUNDS = [
  'bg-avatar-1',
  'bg-avatar-2',
  'bg-avatar-3',
  'bg-avatar-4',
  'bg-avatar-5',
] as const;

const SIZES = {
  sm: 'size-7 text-[11px]',
  md: 'size-9 text-[12px]',
  lg: 'size-12 text-[16px]',
} as const;

interface AvatarProps {
  name: string;
  size?: keyof typeof SIZES;
}

/** Initials on a background colour picked deterministically from the name. */
export function Avatar({ name, size = 'sm' }: AvatarProps) {
  const background = BACKGROUNDS[name.charCodeAt(0) % BACKGROUNDS.length];

  return (
    <div
      aria-hidden="true"
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-full font-semibold text-ink-body',
        SIZES[size],
        background,
      )}
    >
      {getInitials(name)}
    </div>
  );
}
