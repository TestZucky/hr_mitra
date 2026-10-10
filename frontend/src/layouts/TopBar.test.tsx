import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import type { User } from '@/types';
import { TopBar } from './TopBar';

/**
 * The shell, for what it decides: that the places open from a menu button
 * rather than a row of tabs, that the profile is reached through the account,
 * and that signing out asks first.
 */

const A_USER: User = {
  name: 'Asha Menon',
  email: 'asha@northwind.test',
  companyName: 'Northwind Analytics',
  emailVerified: true,
  isOwner: false,
  country: 'IN',
  canUseApp: true,
};

const logout = vi.fn();

afterEach(() => logout.mockReset());

function renderTopBar(user: User = A_USER, at = '/overview') {
  const auth: AuthContextValue = {
    user,
    status: 'authenticated',
    isAuthenticated: true,
    login: vi.fn(),
    completeSignIn: vi.fn(),
    logout,
    applyUser: vi.fn(),
  };
  render(
    <MemoryRouter initialEntries={[at]}>
      <AuthContext value={auth}>
        <TopBar />
      </AuthContext>
    </MemoryRouter>,
  );
}

describe('TopBar', () => {
  it('opens the places from a menu button, and closes once one is chosen', async () => {
    // A drawer rather than a row of tabs (2026-09-27): three tabs filled a
    // phone's bar, and a fourth place would not have fitted.
    renderTopBar();
    const user = userEvent.setup();
    const button = screen.getByRole('button', { name: 'Open menu' });
    expect(button).toHaveAttribute('aria-expanded', 'false');

    await user.click(button);

    expect(button).toHaveAttribute('aria-expanded', 'true');
    const nav = screen.getByRole('navigation', { name: 'Main' });
    expect(within(nav).getByRole('link', { name: 'Overview' })).toHaveAttribute(
      'href',
      '/overview',
    );
    expect(within(nav).getByRole('link', { name: 'Jobs' })).toHaveAttribute('href', '/jobs');
    expect(within(nav).getByRole('link', { name: 'Candidates' })).toHaveAttribute(
      'href',
      '/candidates',
    );

    await user.click(within(nav).getByRole('link', { name: 'Jobs' }));
    expect(button).toHaveAttribute('aria-expanded', 'false');
  });

  it('offers the owner dashboard in the account menu to an owner, and to nobody else', async () => {
    const user = userEvent.setup();
    renderTopBar();
    await user.click(screen.getByRole('button', { name: /asha menon/i }));
    expect(screen.queryByRole('menuitem', { name: 'Admin' })).not.toBeInTheDocument();
    cleanup();

    renderTopBar({ ...A_USER, isOwner: true });
    await user.click(screen.getByRole('button', { name: /asha menon/i }));
    expect(screen.getByRole('menuitem', { name: 'Admin' })).toBeInTheDocument();
  });

  it('opens the report form when an email link asks for it', () => {
    renderTopBar(A_USER, '/overview?report=problem');

    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('keeps the report form shut on an ordinary visit', () => {
    renderTopBar();

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('keeps the brand mark as the way home, to the overview', () => {
    renderTopBar();

    const [brand] = screen.getAllByRole('link', { name: /go to overview/i });
    expect(brand).toHaveAttribute('href', '/overview');
  });

  it('reaches the profile through the account, and calls it what it is', async () => {
    renderTopBar();
    const user = userEvent.setup();

    expect(screen.queryByRole('link', { name: /profile|settings/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /asha menon/i }));

    expect(screen.getByRole('menuitem', { name: 'Profile' })).toBeInTheDocument();
    // Gone with the page it opened. The trail itself is still written, it is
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
});
