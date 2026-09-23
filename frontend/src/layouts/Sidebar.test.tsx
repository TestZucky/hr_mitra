import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import { JobPresenceContext } from '@/features/jobs/jobPresenceContext';
import type { User } from '@/types';
import { Sidebar } from './Sidebar';

/**
 * The shell, for the three things it now decides: that settings are reached
 * through the account rather than through a nav item, that signing out asks
 * first, and that Candidates does not pretend to lead anywhere when there are
 * no openings.
 */

const A_USER: User = {
  name: 'Asha Menon',
  email: 'asha@northwind.test',
  companyName: 'Northwind Analytics',
  emailVerified: true,
};

const logout = vi.fn();

afterEach(() => logout.mockReset());

function renderSidebar({ hasJobs = true }: { hasJobs?: boolean } = {}) {
  const auth: AuthContextValue = {
    user: A_USER,
    status: 'authenticated',
    isAuthenticated: true,
    login: vi.fn(),
    logout,
  };
  render(
    <MemoryRouter>
      <AuthContext value={auth}>
        <JobPresenceContext value={{ hasJobs, report: vi.fn() }}>
          <Sidebar />
        </JobPresenceContext>
      </AuthContext>
    </MemoryRouter>,
  );
}

describe('Sidebar', () => {
  it('has no settings tab — the account opens them', async () => {
    // Settings are about you, and the thing with your name on it is where
    // anybody looks for them. A fourth nav item said they were a section of
    // the product.
    renderSidebar();
    const user = userEvent.setup();

    expect(screen.queryByRole('link', { name: /settings/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /asha menon/i }));

    expect(screen.getByRole('menuitem', { name: /hr settings/i })).toBeInTheDocument();
  });

  it('asks before signing out', async () => {
    // The control is a line in a menu next to the account, and pressing it by
    // accident ends the session and loses whatever was half-typed.
    renderSidebar();
    const user = userEvent.setup();

    await user.click(screen.getByRole('button', { name: /asha menon/i }));
    await user.click(screen.getByRole('menuitem', { name: /sign out/i }));

    expect(await screen.findByText(/sign out\?/i)).toBeInTheDocument();
    expect(logout).not.toHaveBeenCalled();
  });

  it('signs out once the question is answered', async () => {
    renderSidebar();
    const user = userEvent.setup();

    await user.click(screen.getByRole('button', { name: /asha menon/i }));
    await user.click(screen.getByRole('menuitem', { name: /sign out/i }));
    await user.click(screen.getByRole('button', { name: /^sign out$/i }));

    await waitFor(() => expect(logout).toHaveBeenCalledTimes(1));
  });

  it('leaves the session alone when the question is declined', async () => {
    renderSidebar();
    const user = userEvent.setup();

    await user.click(screen.getByRole('button', { name: /asha menon/i }));
    await user.click(screen.getByRole('menuitem', { name: /sign out/i }));
    await user.click(screen.getByRole('button', { name: /cancel/i }));

    expect(logout).not.toHaveBeenCalled();
  });

  it('does not offer candidates when there are no openings', () => {
    // It used to link to the jobs list, which is a nav item that silently does
    // something other than what it says. Candidates only exist inside an
    // opening, so with none there is genuinely nowhere for it to go.
    renderSidebar({ hasJobs: false });

    expect(screen.queryByRole('link', { name: /candidates/i })).not.toBeInTheDocument();
    expect(screen.getByText('Candidates')).toHaveAttribute('aria-disabled', 'true');
  });

  it('offers candidates once there is one', () => {
    renderSidebar({ hasJobs: true });

    expect(screen.getByRole('link', { name: /candidates/i })).toBeInTheDocument();
  });
});
