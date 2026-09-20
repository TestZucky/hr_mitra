import type { LucideIcon } from 'lucide-react';

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  subtitle: string;
}

export function EmptyState({ icon: Icon, title, subtitle }: EmptyStateProps) {
  return (
    <div className="px-6 py-[52px] text-center">
      <Icon size={28} strokeWidth={1.25} className="mx-auto mb-3 text-ink-faint" />
      <div className="mb-1 text-[14px] font-medium text-ink-muted">{title}</div>
      <div className="mx-auto max-w-[320px] text-[13px] text-ink-subtle">{subtitle}</div>
    </div>
  );
}
