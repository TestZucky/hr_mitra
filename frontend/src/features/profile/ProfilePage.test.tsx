import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type * as Env from '@/lib/env';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import { ApiError } from '@/lib/api';
import type { User } from '@/types';
import { ProfilePage } from './ProfilePage';

/**
 * The profile, which is now a form.
 *
 * What earns a test: **only what changed is sent**, a PATCH that carried every
 * box would blank a field the page has not heard of the day the account grows
 * one, and **the email is not editable**, because it is the login and a box
 * that silently could not be saved is worse than a line saying why.
 *
 * The rule from before still holds too: nothing on this page is invented.
 */

const { updateProfile, fetchTotals } = vi.hoisted(() => ({
  updateProfile: vi.fn(),
  fetchTotals: vi.fn(() =>
    Promise.resolve({
      openings: 3,
      openOpenings: 2,
      cvs: 120,
      passed: 30,
      phoneScreens: 12,
      shortlisted: 4,
    }),
  ),
}));
// The dashboard's address is compiled in per environment; the test's own build has none.
vi.mock('@/lib/env', async (importOriginal) => ({
  ...(await importOriginal<typeof Env>()),
  healthDashboardUrl: 'http://localhost:13001/d/hr-mitra',
}));
vi.mock('./api', () => ({ updateProfile, fetchTotals }));
vi.mock('@/features/plan/useFreePlan', () => ({
  useFreePlan: () => ({
    freePlan: {
      cvs: { used: 120, allowance: 500 },
      jobs: { used: 3, allowance: 10 },
      aiPhoneScreens: { used: 12, allowance: 50 },
    },
    refresh: vi.fn(),
  }),
}));

const A_USER: User = {
  name: 'Asha Menon',
  email: 'asha@northwind.test',
  companyName: 'Northwind Analytics',
  emailVerified: true,
  isOwner: false,
  country: 'IN',
  canUseApp: true,
};

const applyUser = vi.fn();

function renderFor(user: User) {
  const value: AuthContextValue = {
    user,
    status: 'authenticated',
    isAuthenticated: true,
    login: vi.fn(),
    completeSignIn: vi.fn(),
    logout: vi.fn(),
    applyUser,
  };
  render(
    <MemoryRouter>
      <AuthContext value={value}>
        <ProfilePage />
      </AuthContext>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  updateProfile.mockReset();
  applyUser.mockReset();
  updateProfile.mockResolvedValue(A_USER);
});

describe('ProfilePage', () => {
  it('shows the signed-in account', () => {
    renderFor(A_USER);

    expect(screen.getByLabelText(/your name/i)).toHaveValue('Asha Menon');
    expect(screen.getByLabelText(/company/i)).toHaveValue('Northwind Analytics');
    // In the header beside the company, and on the sign-in row of the form.
    expect(screen.getByText('Northwind Analytics · asha@northwind.test')).toBeInTheDocument();
    expect(screen.getByText('asha@northwind.test')).toBeInTheDocument();
  });

  it('shows what the HR has done here and how much of the free plan is used', async () => {
    renderFor(A_USER);

    expect(await screen.findByText('120')).toBeVisible();
    expect(screen.getByText('30 passed (25%)')).toBeVisible();
    expect(screen.getByText('2 open now')).toBeVisible();
    expect(screen.getByRole('meter', { name: 'CVs used' })).toHaveAttribute('aria-valuenow', '120');
  });

  it('is where the archive is reached from, below the save button', () => {
    renderFor(A_USER);

    const link = screen.getByRole('link', { name: /archived openings/i });
    expect(link).toHaveAttribute('href', '/jobs/archived');
    const save = screen.getByRole('button', { name: /save changes/i });
    expect(save.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('sends only the field that changed', async () => {
    renderFor(A_USER);

    await userEvent.clear(screen.getByLabelText(/your name/i));
    await userEvent.type(screen.getByLabelText(/your name/i), 'Asha R Menon');
    await userEvent.click(screen.getByRole('button', { name: /save changes/i }));

    // Not `{ name, companyName }`: a PATCH that carries every box is one that
    // overwrites whatever it happens to be holding.
    expect(updateProfile).toHaveBeenCalledWith({ name: 'Asha R Menon' });
  });

  it('clears a company rather than saving an empty one', async () => {
    renderFor(A_USER);

    await userEvent.clear(screen.getByLabelText(/company/i));
    await userEvent.click(screen.getByRole('button', { name: /save changes/i }));

    // An empty box is somebody who does not have one, not a company called "".
    expect(updateProfile).toHaveBeenCalledWith({ companyName: null });
  });

  it('does not offer the email as a field', () => {
    // It is the login. A box that silently cannot be saved is worse than a
    // line of text that says why.
    renderFor(A_USER);

    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
    expect(screen.getByText(/this is how you sign in/i)).toBeVisible();
  });

  it('cannot be saved until something has changed', async () => {
    renderFor(A_USER);

    expect(screen.getByRole('button', { name: /save changes/i })).toBeDisabled();

    await userEvent.type(screen.getByLabelText(/company/i), ' Ltd');

    expect(screen.getByRole('button', { name: /save changes/i })).toBeEnabled();
  });

  it('tells the rest of the app who the account is now', async () => {
    const updated = { ...A_USER, name: 'Asha R Menon' };
    updateProfile.mockResolvedValue(updated);
    renderFor(A_USER);

    await userEvent.type(screen.getByLabelText(/your name/i), '!');
    await userEvent.click(screen.getByRole('button', { name: /save changes/i }));

    // The top bar carries the name, and the save already answered with it,
    // asking the server again for what is in hand would be a second request.
    expect(applyUser).toHaveBeenCalledWith(updated);
    expect(await screen.findByText('Saved')).toBeVisible();
  });

  it('puts a refusal under the field it is about', async () => {
    updateProfile.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Check what you typed.',
        fieldErrors: [{ field: 'name', message: 'must not be empty' }],
      }),
    );
    renderFor(A_USER);

    await userEvent.clear(screen.getByLabelText(/your name/i));
    await userEvent.type(screen.getByLabelText(/your name/i), ' ');
    await userEvent.click(screen.getByRole('button', { name: /save changes/i }));

    expect(await screen.findByText('must not be empty')).toBeVisible();
    expect(screen.getByLabelText(/your name/i)).toHaveAttribute('aria-invalid', 'true');
  });

  it('says a save failed rather than looking like it worked', async () => {
    updateProfile.mockRejectedValue(
      new ApiError({ status: 0, code: 'NETWORK_FAILURE', message: 'Could not reach the server.' }),
    );
    renderFor(A_USER);

    await userEvent.type(screen.getByLabelText(/your name/i), '!');
    await userEvent.click(screen.getByRole('button', { name: /save changes/i }));

    expect(await screen.findByText('Could not reach the server.')).toBeVisible();
    expect(screen.queryByText('Saved')).not.toBeInTheDocument();
  });

  it('shows an empty box for an account with no company', () => {
    // Nullable: it is asked for at signup and an older account may not have one.
    renderFor({ ...A_USER, companyName: null });

    expect(screen.getByLabelText(/company/i)).toHaveValue('');
  });

  it('invents nothing', () => {
    renderFor(A_USER);

    // Every one of these was on this page, stored nowhere and changeable by
    // nobody. A test, so putting one back has to be a decision.
    for (const invented of [
      /acme/i,
      /priya nair/i,
      /auto-reject/i,
      /auto-pass/i,
      /screening model/i,
      /notifications/i,
    ]) {
      expect(screen.queryByText(invented)).not.toBeInTheDocument();
    }
  });

  it('offers the owner tools to an owner, and to nobody else', () => {
    // T41a: a signpost only, the pages behind it check for themselves.
    renderFor(A_USER);
    expect(screen.queryByText('Owner tools')).not.toBeInTheDocument();
    cleanup();

    renderFor({ ...A_USER, isOwner: true });
    expect(screen.getByText('Owner tools')).toBeVisible();
    expect(screen.getByRole('link', { name: /overview/i })).toHaveAttribute('href', '/admin');
    expect(screen.getByRole('link', { name: /queue/i })).toHaveAttribute(
      'href',
      '/admin?tab=queue',
    );
    // The dashboard itself, in its own tab, not Grafana's front page.
    const health = screen.getByRole('link', { name: /product health/i });
    expect(health).toHaveAttribute('href', 'http://localhost:13001/d/hr-mitra');
    expect(health).toHaveAttribute('target', '_blank');
  });
});
