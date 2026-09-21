import { createContext } from 'react';
import type { User } from '@/types';

/**
 * Whether the app knows who is signed in yet.
 *
 * Three states, not a boolean, because `GET /auth/me` is a request: on every
 * page load there is a moment when the answer is not known. Treating that
 * moment as signed-out would send a signed-in HR to the login screen on every
 * refresh, so `RequireAuth` waits on `checking` rather than redirecting.
 */
export type AuthStatus = 'checking' | 'authenticated' | 'signedOut';

export interface AuthContextValue {
  user: User | null;
  status: AuthStatus;
  isAuthenticated: boolean;
  /** Rejects with `ApiError` so the form can show why. */
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);
