import { ArrowLeft } from 'lucide-react';
import { Link } from 'react-router';
import { cn } from '@/lib/cn';
import { buttonStyles } from './buttonStyles';

interface BackButtonProps {
  to: string;
  label?: string;
  className?: string;
}

export function BackButton({ to, label = 'Go back', className }: BackButtonProps) {
  return (
    <Link
      to={to}
      aria-label={label}
      className={cn(buttonStyles({ variant: 'ghost', size: 'icon' }), className)}
    >
      <ArrowLeft size={16} strokeWidth={1.75} />
    </Link>
  );
}
