import { TriangleAlert } from 'lucide-react';
import { Navigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/EmptyState';
import { PageHeader } from '@/components/ui/PageHeader';
import { useAuth } from '@/features/auth/useAuth';
import { paths } from '@/routes/paths';
import type { AdminOverview } from '@/types';
import { CvsPerDayChart } from './components/CvsPerDayChart';
import { HrUsersTable } from './components/HrUsersTable';
import { StatTile } from './components/StatTile';
import { useAdminOverview } from './useAdminOverview';
import { useHrUsers } from './useHrUsers';

/**
 * The owner's view of the whole product (T41, D19): counts across every HR,
 * CVs per day, and every HR with their own counts.
 *
 * **Anybody else is sent where an unknown address sends them** — the jobs
 * list — without a request being made. That is a courtesy, not the guard: the
 * API answers 404 to them whatever this page does.
 */
export function AdminPage() {
  const { user } = useAuth();
  if (!user?.isOwner) return <Navigate to={paths.jobs} replace />;
  return <OwnerDashboard />;
}

function OwnerDashboard() {
  const { overview, status, error, retry } = useAdminOverview();
  const hrUsers = useHrUsers();

  return (
    <div className="p-4 sm:p-6 lg:p-10">
      <PageHeader title="Admin" subtitle="The whole product, across every HR. Counts only." />

      {status === 'loading' && (
        <div className="p-14 text-center text-[14px] text-ink-muted">Loading…</div>
      )}
      {status === 'error' && (
        <EmptyState
          icon={TriangleAlert}
          title="Could not load the numbers"
          subtitle={error?.message ?? ''}
          action={
            <Button variant="ghost" onClick={retry}>
              Try again
            </Button>
          }
        />
      )}
      {overview && <Overview overview={overview} />}

      <h2 className="mt-10 mb-3 text-[15px] font-semibold tracking-[-0.2px] text-ink">HRs</h2>
      {hrUsers.status === 'loading' && (
        <div className="p-10 text-center text-[14px] text-ink-muted">Loading HRs…</div>
      )}
      {hrUsers.status === 'error' && hrUsers.hrUsers.length === 0 && (
        <EmptyState
          icon={TriangleAlert}
          title="Could not load the HRs"
          subtitle={hrUsers.error?.message ?? ''}
          action={
            <Button variant="ghost" onClick={hrUsers.retry}>
              Try again
            </Button>
          }
        />
      )}
      {hrUsers.status !== 'loading' && (hrUsers.hrUsers.length > 0 || !hrUsers.error) && (
        <HrUsersTable hrUsers={hrUsers.hrUsers} />
      )}
      {hrUsers.hasMore && (
        <div className="mt-5 flex justify-center">
          <Button variant="ghost" onClick={hrUsers.loadMore} disabled={hrUsers.isLoadingMore}>
            {hrUsers.isLoadingMore ? 'Loading…' : 'Load more HRs'}
          </Button>
        </div>
      )}
    </div>
  );
}

function Overview({ overview }: { overview: AdminOverview }) {
  const { hrUsers, openings, cvs, screenings } = overview;
  return (
    <>
      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile
          label="HRs"
          value={hrUsers.total}
          detail={`${hrUsers.verified} verified · ${hrUsers.newLast7Days} new this week · ${hrUsers.newLast30Days} in 30 days`}
        />
        <StatTile
          label="Openings"
          value={openings.total}
          detail={`${openings.byStatus.OPEN} open · ${openings.byStatus.DRAFT} draft · ${openings.byStatus.HOLD} on hold · ${openings.byStatus.CLOSED} closed · ${openings.archived} archived`}
        />
        <StatTile
          label="CVs"
          value={cvs.total}
          detail={`${cvs.newLast7Days} this week · ${cvs.newLast30Days} in 30 days · ${cvs.failed} could not be screened`}
        />
        <StatTile
          label="Screened"
          value={screenings.PASS + screenings.REVIEW + screenings.REJECT}
          detail={`${screenings.PASS} pass · ${screenings.REVIEW} review · ${screenings.REJECT} reject`}
        />
      </div>
      <CvsPerDayChart perDay={cvs.perDay} />
    </>
  );
}
