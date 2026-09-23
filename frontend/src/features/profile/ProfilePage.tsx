import { Building2, Mail, User } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { Card, CardHeader } from '@/components/ui/Card';
import { PageHeader } from '@/components/ui/PageHeader';
import { useAuth } from '@/features/auth/useAuth';

/**
 * Your profile: who the account says you are.
 *
 * **Called that rather than "settings".** Settings promise knobs, and this
 * product has none to offer yet — what the page holds is a name, an address and
 * a company, which is a profile. The menu entry says "Update your profile" for
 * the same reason.
 *
 * **Everything invented is gone.** The screen once carried a company, a primary
 * contact, screening thresholds and notification preferences — none stored
 * anywhere, none changeable. Plausible-looking text is worse than a short page:
 * it reads as a promise that those things are configured. They come back as the
 * features that own them arrive — thresholds with screening (E2), notifications
 * when something sends one.
 *
 * Reached from the account at the right-hand end of the top bar, which is the
 * first place anybody looks for a page about themselves.
 */

interface RowProps {
  icon: LucideIcon;
  label: string;
  /** `—` rather than an empty cell, so a missing value reads as absent rather
   * than as a rendering bug. */
  value: string | null;
}

function Row({ icon: Icon, label, value }: RowProps) {
  return (
    <div className="flex items-center gap-3.5 border-t border-line-soft px-5 py-4 first:border-t-0">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-control bg-surface-muted text-ink-subtle">
        <Icon size={16} strokeWidth={1.75} aria-hidden />
      </span>
      <dt className="text-[13px] text-ink-muted">{label}</dt>
      <dd className="ml-auto min-w-0 truncate text-right text-[13.5px] font-medium text-ink">
        {value || '—'}
      </dd>
    </div>
  );
}

export function ProfilePage() {
  const { user } = useAuth();

  // `RequireAuth` means this page is never reached without one; the check is
  // for the type, not for a state that happens.
  if (!user) return null;

  return (
    <div className="mx-auto max-w-[680px] p-4 sm:p-6 lg:p-10">
      <PageHeader title="Your profile" subtitle="Who this account says you are." />

      <Card className="mb-5">
        <CardHeader>Account</CardHeader>
        <dl className="py-1">
          <Row icon={User} label="Name" value={user.name} />
          <Row icon={Mail} label="Work email" value={user.email} />
          <Row icon={Building2} label="Company" value={user.companyName} />
        </dl>
      </Card>

      {/* Not a feature that is coming "soon" — just the truthful reason the
          page is short, so nobody goes looking for settings it does not have. */}
      <p className="text-[13px] leading-[1.6] text-ink-muted">
        There is nothing else to change yet. Screening and notification settings arrive with the
        features that use them.
      </p>
    </div>
  );
}
