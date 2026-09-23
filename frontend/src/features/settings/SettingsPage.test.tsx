import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { AuthContext, type AuthContextValue } from '@/features/auth/authContext';
import type { User } from '@/types';
import { SettingsPage } from './SettingsPage';

/**
 * The settings screen shows the account and nothing else.
 *
 * The rule worth holding: **nothing here is invented.** The page used to carry
 * a company, a contact, screening thresholds and notification preferences, none
 * of which were stored anywhere or changeable — and which read as a promise that
 * they were configured.
 */

const A_USER: User = {
  name: 'Asha Menon',
  email: 'asha@northwind.test',
  companyName: 'Northwind Analytics',
  emailVerified: true,
};

function renderFor(user: User) {
  const value: AuthContextValue = {
    user,
    status: 'authenticated',
    isAuthenticated: true,
    login: vi.fn(),
    logout: vi.fn(),
  };
  render(
    // The page links to the activity screen now, so it needs somewhere to
    // link from.
    <MemoryRouter>
      <AuthContext value={value}>
        <SettingsPage />
      </AuthContext>
    </MemoryRouter>,
  );
}

describe('SettingsPage', () => {
  it('shows the signed-in account', () => {
    renderFor(A_USER);

    expect(screen.getByText('Asha Menon')).toBeInTheDocument();
    expect(screen.getByText('asha@northwind.test')).toBeInTheDocument();
    expect(screen.getByText('Northwind Analytics')).toBeInTheDocument();
  });

  it('does not ask whether the address is confirmed', () => {
    // It always is. Signing in is refused until it has been (T06.4c), so every
    // account that can reach this page has a confirmed address and the row
    // could only ever have said "Yes" — a fact nobody needs restating.
    renderFor(A_USER);

    expect(screen.queryByText(/email confirmed/i)).not.toBeInTheDocument();
  });

  it('says a company is missing rather than leaving a blank', () => {
    // Nullable: it is asked for at signup and an older account may not have one.
    renderFor({ ...A_USER, companyName: null });

    expect(screen.getByText('—')).toBeInTheDocument();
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
});
