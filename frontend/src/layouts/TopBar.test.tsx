import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import { JobPresenceContext } from '@/features/jobs/jobPresenceContext';
import type { User } from '@/types';
import { TopBar } from './TopBar';

/**
 * The shell, for what it decides: that the product is two destinations, that
 * the profile is reached through the account rather than through a nav item,
 * that signing out asks first, and that Candidates does not pretend to lead
 * anywhere when there are no openings.
 */

const A_USER: User = {
  name: 'Asha Menon',
  email: 'asha@northwind.test',
  companyName: 'Northwind Analytics',
  emailVerified: true,
};

const logout = vi.fn();

afterEach(() => logout.mockReset());

function renderTopBar({ hasJobs = true }: { hasJobs?: boolean } = {}) {
  const auth: AuthContextValue = {
    user: A_USER,
    status: 'authenticated',
    isAuthenticated: true,
    login: vi.fn(),
    logout,
    applyUser: vi.fn(),
  };
  render(
    <MemoryRouter>
      <AuthContext value={auth}>
        <JobPresenceContext value={{ hasJobs, report: vi.fn() }}>
          <TopBar />
        </JobPresenceContext>
      </AuthContext>
    </MemoryRouter>,
  );
}

describe('TopBar', () => {
  it('navigates to two places and no more', () => {
    // Jobs and Candidates are the product. Anything else in this row — a
    // profile tab, an archive tab — says that thing is a section of the
    // product rather than a page about you or a drawer you occasionally open.
    renderTopBar();

    const nav = screen.getByRole('navigation', { name: 'Main' });
    expect(nav).toHaveTextContent('Jobs');
    expect(nav).toHaveTextContent('Candidates');
    expect(nav.textContent).toBe('JobsCandidates');
  });

  it('reaches the profile through the account, and calls it what it is', async () => {
    renderTopBar();
    const user = userEvent.setup();

    expect(screen.queryByRole('link', { name: /profile|settings/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /asha menon/i }));

    expect(screen.getByRole('menuitem', { name: /update your profile/i })).toBeInTheDocument();
    // Gone with the page it opened. The trail itself is still written — it is
    // the screen that has been taken away.
    expect(screen.queryByRole('menuitem', { name: /activity/i })).not.toBeInTheDocument();
  });

  it('asks before signing out', async () => {
    // The control is a line in a menu next to the account, and pressing it by
    // accident ends the session and loses whatever was half-typed.
    renderTopBar();
    const user = userEvent.setup();

    await user.click(screen.getByRole('button', { name: /asha menon/i }));
    await user.click(screen.getByRole('menuitem', { name: /sign out/i }));

    expect(await screen.findByText(/sign out\?/i)).toBeInTheDocument();
    expect(logout).not.toHaveBeenCalled();
  });

  it('signs out once the question is answered', async () => {
    renderTopBar();
    const user = userEvent.setup();

    await user.click(screen.getByRole('button', { name: /asha menon/i }));
    await user.click(screen.getByRole('menuitem', { name: /sign out/i }));
    await user.click(screen.getByRole('button', { name: /^sign out$/i }));

    await waitFor(() => expect(logout).toHaveBeenCalledTimes(1));
  });

  it('leaves the session alone when the question is declined', async () => {
    renderTopBar();
    const user = userEvent.setup();

    await user.click(screen.getByRole('button', { name: /asha menon/i }));
    await user.click(screen.getByRole('menuitem', { name: /sign out/i }));
    await user.click(screen.getByRole('button', { name: /cancel/i }));

    expect(logout).not.toHaveBeenCalled();
  });

  it('does not offer candidates when there are no openings', () => {
    // It links to the jobs list underneath, which is a nav item that silently
    // does something other than what it says. Candidates only exist inside an
    // opening, so with none there is genuinely nowhere for it to go.
    renderTopBar({ hasJobs: false });

    expect(screen.queryByRole('link', { name: /candidates/i })).not.toBeInTheDocument();
    expect(screen.getByText('Candidates')).toHaveAttribute('aria-disabled', 'true');
  });

  it('offers candidates once there is one', () => {
    renderTopBar({ hasJobs: true });

    expect(screen.getByRole('link', { name: /candidates/i })).toBeInTheDocument();
  });
});
