import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import { paths } from '@/routes/paths';
import type { AdminHrUser, AdminOverview, User } from '@/types';
import { AdminPage } from './AdminPage';

/**
 * The owner dashboard (T41.4). What earns a test: an HR who is not an owner
 * never sees it and never asks for it; an owner sees the counts, every day of
 * the month including the empty ones, and every HR a page at a time.
 */

const { fetchOverview, fetchHrUsers } = vi.hoisted(() => ({
  fetchOverview: vi.fn(),
  fetchHrUsers: vi.fn(),
}));
vi.mock('./api', () => ({ fetchOverview, fetchHrUsers }));

const OWNER: User = {
  name: 'Asha Menon',
  email: 'asha@northwind.test',
  companyName: 'Northwind Analytics',
  emailVerified: true,
  isOwner: true,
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
};

function hr(overrides: Partial<AdminHrUser> = {}): AdminHrUser {
  return {
    id: 'hr-1',
    email: 'rahul@bluepeak.test',
    signedUpAt: '2026-09-20T10:00:00Z',
    verified: true,
    openings: 2,
    cvs: 14,
    lastActiveAt: '2026-09-24T10:00:00Z',
    ...overrides,
  };
}

function renderPage(user: User) {
  const auth: AuthContextValue = {
    user,
    status: 'authenticated',
    isAuthenticated: true,
    login: vi.fn(),
    logout: vi.fn(),
    applyUser: vi.fn(),
  };
  render(
    <MemoryRouter initialEntries={[paths.admin]}>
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
});

describe('AdminPage', () => {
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
    // Thirty days, the quiet ones included — a zero is a day, not a gap.
    expect(screen.getAllByTestId('cv-day')).toHaveLength(30);
    const table = screen.getByRole('table', { name: 'CVs uploaded per day, last 30 days' });
    expect(within(table).getAllByRole('row')).toHaveLength(31);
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
});
