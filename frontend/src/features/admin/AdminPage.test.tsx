import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import type * as Env from '@/lib/env';
import { paths } from '@/routes/paths';
import type { AdminHrUser, AdminOverview, QueueTaskRun, User } from '@/types';
import { AdminPage } from './AdminPage';

/**
 * The owner dashboard (T41.4). What earns a test: an HR who is not an owner
 * never sees it and never asks for it; an owner sees the counts, every day of
 * the month including the empty ones, and every HR a page at a time.
 */

const { fetchOverview, fetchHrUsers, fetchQueueNow, fetchQueueTasks } = vi.hoisted(() => ({
  fetchOverview: vi.fn(),
  fetchHrUsers: vi.fn(),
  fetchQueueNow: vi.fn(),
  fetchQueueTasks: vi.fn(),
}));
vi.mock('./api', () => ({ fetchOverview, fetchHrUsers, fetchQueueNow, fetchQueueTasks }));
// The dashboard's address is compiled in per environment; the test's own build has none.
vi.mock('@/lib/env', async (importOriginal) => ({
  ...(await importOriginal<typeof Env>()),
  healthDashboardUrl: 'http://localhost:13001/d/hr-mitra',
}));

const OWNER: User = {
  name: 'Asha Menon',
  email: 'asha@northwind.test',
  companyName: 'Northwind Analytics',
  emailVerified: true,
  isOwner: true,
  country: 'IN',
  canUseApp: true,
};

const OVERVIEW: AdminOverview = {
  hrUsers: { total: 12, verified: 9, newLast7Days: 3, newLast30Days: 7 },
  openings: { total: 20, byStatus: { DRAFT: 4, OPEN: 10, HOLD: 1, CLOSED: 5 }, archived: 2 },
  cvs: {
    total: 340,
    newLast7Days: 40,
    newLast30Days: 120,
    failed: 6,
    perDay: Array.from({ length: 30 }, (_, index) => ({
      day: `2026-09-${String(index + 1).padStart(2, '0')}`,
      count: index % 3 === 0 ? 0 : index,
    })),
  },
  screenings: { PASS: 100, REVIEW: 150, REJECT: 80 },
  waitingCountries: [{ code: 'KE', name: 'Kenya', hrUsers: 3, jds: 1 }],
};

function hr(overrides: Partial<AdminHrUser> = {}): AdminHrUser {
  return {
    id: 'hr-1',
    email: 'rahul@bluepeak.test',
    signedUpAt: '2026-09-20T10:00:00Z',
    verified: true,
    country: 'IN',
    openings: 2,
    cvs: 14,
    lastActiveAt: '2026-09-24T10:00:00Z',
    ...overrides,
  };
}

function run(overrides: Partial<QueueTaskRun> = {}): QueueTaskRun {
  return {
    id: 1,
    task: 'screen_application',
    subjectId: '01a0d818-ba7d-7c63-af4e-967bcf808003',
    hrEmail: 'asha@northwind.test',
    state: 'SUCCEEDED',
    attempt: 1,
    queuedAt: '2026-09-25T10:00:00Z',
    startedAt: '2026-09-25T10:00:01Z',
    finishedAt: '2026-09-25T10:00:12Z',
    durationMs: 11000,
    errorType: null,
    failureReason: null,
    stuck: false,
    ...overrides,
  };
}

function renderPage(user: User, path: string = paths.admin) {
  const auth: AuthContextValue = {
    user,
    status: 'authenticated',
    isAuthenticated: true,
    login: vi.fn(),
    completeSignIn: vi.fn(),
    logout: vi.fn(),
    applyUser: vi.fn(),
  };
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext value={auth}>
        <Routes>
          <Route path={paths.admin} element={<AdminPage />} />
          <Route path={paths.jobs} element={<p>The jobs list</p>} />
        </Routes>
      </AuthContext>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  fetchOverview.mockReset().mockResolvedValue(OVERVIEW);
  fetchHrUsers.mockReset().mockResolvedValue({ items: [hr()], nextCursor: null });
  fetchQueueNow.mockReset().mockResolvedValue({
    now: { waiting: 4, running: 2, scheduledRetries: 1 },
    last24Hours: [{ task: 'screen_application', succeeded: 30, failed: 2, retried: 5 }],
  });
  fetchQueueTasks.mockReset().mockResolvedValue({ items: [run()], nextCursor: null });
});

describe('AdminPage', () => {
  it('links to the Grafana dashboard beside the tabs, in a new tab', async () => {
    renderPage(OWNER);

    const link = await screen.findByRole('link', { name: /product health/i });
    expect(link).toHaveAttribute('href', 'http://localhost:13001/d/hr-mitra');
    // Away from the app, so it must not replace it, and must not hand
    // Grafana a handle on this window.
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  });

  it('sends an HR who is not an owner to the jobs list without asking the API', async () => {
    renderPage({ ...OWNER, isOwner: false });

    expect(await screen.findByText('The jobs list')).toBeVisible();
    expect(fetchOverview).not.toHaveBeenCalled();
    expect(fetchHrUsers).not.toHaveBeenCalled();
  });

  it('shows an owner the counts and every day of the month', async () => {
    renderPage(OWNER);

    expect(await screen.findByText('340')).toBeVisible();
    expect(screen.getByText('10 open · 4 draft · 1 on hold · 5 closed · 2 archived')).toBeVisible();
    expect(screen.getByText('100 pass · 150 review · 80 reject')).toBeVisible();
    // Thirty days, the quiet ones included, a zero is a day, not a gap.
    expect(screen.getAllByTestId('cv-day')).toHaveLength(30);
    const table = screen.getByRole('table', { name: 'CVs uploaded per day, last 30 days' });
    expect(within(table).getAllByRole('row')).toHaveLength(31);
    // Where interest comes from: countries not offered yet.
    const kenya = screen.getByText('Kenya').closest('tr') as HTMLElement;
    expect(
      within(kenya)
        .getAllByRole('cell')
        .map((cell) => cell.textContent),
    ).toEqual(['Kenya', '3', '1']);
  });

  it('lists every HR a page at a time', async () => {
    fetchHrUsers
      .mockResolvedValueOnce({ items: [hr()], nextCursor: 'hr-1' })
      .mockResolvedValueOnce({
        items: [
          hr({ id: 'hr-2', email: 'meera@example.test', verified: false, lastActiveAt: null }),
        ],
        nextCursor: null,
      });
    renderPage(OWNER);

    expect(await screen.findByText('rahul@bluepeak.test')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Load more HRs' }));

    const meera = (await screen.findByText('meera@example.test')).closest('tr') as HTMLElement;
    expect(fetchHrUsers).toHaveBeenLastCalledWith('hr-1');
    expect(within(meera).getByText('Not yet')).toBeVisible();
    expect(screen.getByText('rahul@bluepeak.test')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Load more HRs' })).not.toBeInTheDocument();
  });

  it('shows the queue on its own tab: counts, the last day, and every task', async () => {
    fetchQueueTasks.mockResolvedValue({
      items: [
        run({ id: 2, state: 'RUNNING', stuck: true, durationMs: null, finishedAt: null }),
        run({
          id: 1,
          state: 'FAILED',
          attempt: 3,
          errorType: 'TimeoutError',
          failureReason: 'We could not read this CV after several attempts.',
        }),
      ],
      nextCursor: null,
    });
    renderPage(OWNER, `${paths.admin}?tab=queue`);

    expect(await screen.findByText('Scheduled to retry')).toBeVisible();
    expect(fetchOverview).not.toHaveBeenCalled();
    const lastDay = screen.getByText('Last 24 hours').closest('div')?.parentElement as HTMLElement;
    const screening = within(lastDay).getByText('Screen a CV').closest('tr') as HTMLElement;
    expect(within(screening).getByText('30')).toBeVisible();

    const stuck = (await screen.findByText('Stuck')).closest('tr') as HTMLElement;
    expect(within(stuck).getByText('Running')).toBeVisible();
    const failed = screen.getByText('TimeoutError').closest('tr') as HTMLElement;
    expect(
      within(failed).getByText('We could not read this CV after several attempts.'),
    ).toBeVisible();
  });

  it('asks the server for the tasks in the state chosen', async () => {
    renderPage(OWNER, `${paths.admin}?tab=queue`);
    await screen.findByText('Scheduled to retry');

    await userEvent.click(screen.getByRole('button', { name: 'Failed' }));

    expect(fetchQueueTasks).toHaveBeenLastCalledWith(
      { task: undefined, state: 'FAILED' },
      expect.any(AbortSignal),
    );
  });
});
