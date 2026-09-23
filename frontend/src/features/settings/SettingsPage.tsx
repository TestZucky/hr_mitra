import { Building2, History, Mail, User } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card, CardHeader } from '@/components/ui/Card';
import { PageHeader } from '@/components/ui/PageHeader';
import { useAuth } from '@/features/auth/useAuth';
import { paths } from '@/routes/paths';

/**
 * What the account actually is, from `GET /auth/me`.
 *
 * **Everything else that used to be here is gone.** The screen carried a
 * company, a primary contact, screening thresholds and notification
 * preferences — all invented, none stored anywhere, and none of them settings a
 * person could change. Plausible-looking text is worse than a short page: it
 * reads as a promise that those things are configured, and next to a sidebar
 * naming the real signed-in HR it was simply wrong.
 *
 * They come back as the features that own them arrive — thresholds with
 * screening (E2), notifications when something sends one.
 *
 * Reached from the account at the bottom of the sidebar rather than from a nav
 * item, which is the first place anybody looks for settings about themselves.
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

export function SettingsPage() {
  const { user } = useAuth();

  // `RequireAuth` means this page is never reached without one; the check is
  // for the type, not for a state that happens.
  if (!user) return null;

  return (
    <div className="mx-auto max-w-[680px] p-4 sm:p-6 lg:p-10">
      <PageHeader title="HR settings" subtitle="Your account, as we hold it." />

      <Card className="mb-5">
        <CardHeader>Account</CardHeader>
        <dl className="py-1">
          <Row icon={User} label="Name" value={user.name} />
          <Row icon={Mail} label="Work email" value={user.email} />
          <Row icon={Building2} label="Company" value={user.companyName} />
        </dl>
      </Card>

      {/* The one thing on this page that is not a fact about the account: what
          has been *done* with it. Its own screen rather than a section here,
          because it pages and filters and this page is a short list of
          values. */}
      <Card className="mb-5">
        <CardHeader>Security</CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-4 px-5 py-5">
          <div className="min-w-0">
            <div className="text-[13.5px] font-medium text-ink">Account activity</div>
            <p className="mt-1 max-w-[42ch] text-[13px] leading-[1.6] text-ink-muted">
              Every sign-in and every change, including the ones that were refused. Only you can see
              it.
            </p>
          </div>
          <Link to={paths.activity} className={buttonStyles({ variant: 'ghost' })}>
            <History size={14} strokeWidth={1.75} /> View activity
          </Link>
        </div>
      </Card>

      {/* Not a feature that is coming "soon" — just the truthful reason the
          page is short, so nobody goes looking for the settings it used to
          claim to have. */}
      <p className="text-[13px] leading-[1.6] text-ink-muted">
        There is nothing else to change yet. Screening and notification settings arrive with the
        features that use them.
      </p>
    </div>
  );
}
