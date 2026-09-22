import { History } from 'lucide-react';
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
 */

/** `—` rather than an empty cell, so a missing value reads as absent rather
 * than as a rendering bug. */
function Value({ children }: { children: string | null }) {
  return <dd className="text-right font-medium text-ink">{children || '—'}</dd>;
}

export function SettingsPage() {
  const { user } = useAuth();

  // `RequireAuth` means this page is never reached without one; the check is
  // for the type, not for a state that happens.
  if (!user) return null;

  return (
    <div className="max-w-[640px] p-4 sm:p-6 lg:p-8">
      <PageHeader title="Settings" />

      <Card className="mb-4">
        <CardHeader>Account</CardHeader>
        <dl className="py-2">
          <div className="flex items-center justify-between gap-4 px-5 py-2.5 text-[13px]">
            <dt className="text-ink-muted">Name</dt>
            <Value>{user.name}</Value>
          </div>
          <div className="flex items-center justify-between gap-4 border-t border-line-soft px-5 py-2.5 text-[13px]">
            <dt className="text-ink-muted">Work email</dt>
            <Value>{user.email}</Value>
          </div>
          <div className="flex items-center justify-between gap-4 border-t border-line-soft px-5 py-2.5 text-[13px]">
            <dt className="text-ink-muted">Email confirmed</dt>
            {/* The banner offers the resend; this only answers the question,
                so that somebody who dismissed the banner can still find out. */}
            <dd className="text-right font-medium text-ink">
              {user.emailVerified ? 'Yes' : 'Not yet'}
            </dd>
          </div>
          <div className="flex items-center justify-between gap-4 border-t border-line-soft px-5 py-2.5 text-[13px]">
            <dt className="text-ink-muted">Company</dt>
            <Value>{user.companyName}</Value>
          </div>
        </dl>
      </Card>

      {/* The one thing on this page that is not a fact about the account: what
          has been *done* with it. Its own screen rather than a section here,
          because it pages and filters and this page is a short list of
          values. */}
      <Card className="mb-4">
        <CardHeader>Security</CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
          <div className="min-w-0">
            <div className="text-[13px] text-ink">Account activity</div>
            <p className="mt-0.5 text-[12px] text-ink-muted">
              Every sign-in and every change, including the ones that were refused. Only you can see
              it.
            </p>
          </div>
          <Link to={paths.activity} className={buttonStyles({ variant: 'ghost' })}>
            <History size={13} strokeWidth={1.75} /> View activity
          </Link>
        </div>
      </Card>

      {/* Not a feature that is coming "soon" — just the truthful reason the
          page is short, so nobody goes looking for the settings it used to
          claim to have. */}
      <p className="text-[13px] text-ink-muted">
        There is nothing else to change yet. Screening and notification settings arrive with the
        features that use them.
      </p>
    </div>
  );
}
