import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { currentUser } from '@/mocks';
import type { User } from '@/types';
import { AuthContext, type AuthContextValue } from './authContext';

const SESSION_KEY = 'hr-mitra.session';
const FAKE_LATENCY_MS = 600;

function readSession(): User | null {
  return sessionStorage.getItem(SESSION_KEY) ? currentUser : null;
}

/**
 * Placeholder auth: any credentials sign in as the mock user, and a flag in
 * sessionStorage keeps the session across reloads. Replace `login`/`logout`
 * with real API calls once the backend exists.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(readSession);

  const login = useCallback(async () => {
    await new Promise((resolve) => setTimeout(resolve, FAKE_LATENCY_MS));
    sessionStorage.setItem(SESSION_KEY, '1');
    setUser(currentUser);
  }, []);

  const logout = useCallback(() => {
    sessionStorage.removeItem(SESSION_KEY);
    setUser(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, isAuthenticated: user !== null, login, logout }),
    [user, login, logout],
  );

  return <AuthContext value={value}>{children}</AuthContext>;
}
