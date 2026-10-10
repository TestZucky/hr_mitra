import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import type { User } from '@/types';
import { AuthContext, type AuthContextValue } from './authContext';
import { RequireAuth } from './RequireAuth';

/** An HR from a country the app does not work in yet is signed in, but sees
 * that we will reach out instead of the app (2026-10-11). */

function renderAs(user: User) {
  const value: AuthContextValue = {
    user,
    status: 'authenticated',
    isAuthenticated: true,
    login: vi.fn(),
    completeSignIn: vi.fn(),
    logout: vi.fn(),
    applyUser: vi.fn(),
  };
  render(
    <MemoryRouter>
      <AuthContext value={value}>
        <Routes>
          <Route element={<RequireAuth />}>
            <Route path="/" element={<p>The app</p>} />
          </Route>
        </Routes>
      </AuthContext>
    </MemoryRouter>,
  );
}

const ASHA: User = {
  name: 'Asha Menon',
  email: 'asha@northwind.test',
  companyName: null,
  emailVerified: true,
  isOwner: false,
  country: 'IN',
  canUseApp: true,
};

describe('RequireAuth', () => {
  it('lets an HR in a country we offer into the app', () => {
    renderAs(ASHA);

    expect(screen.getByText('The app')).toBeInTheDocument();
  });

  it('shows an HR elsewhere that we will reach out, not the app', () => {
    renderAs({ ...ASHA, country: 'KE', canUseApp: false });

    expect(screen.getByRole('heading')).toHaveTextContent('not available in Kenya yet');
    expect(screen.getByText('asha@northwind.test')).toBeInTheDocument();
    expect(screen.queryByText('The app')).not.toBeInTheDocument();
  });
});
