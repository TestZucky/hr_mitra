import { createContext } from 'react';
import type { User } from '@/types';
import type { SignInOutcome } from './api';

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
  /** Rejects with `ApiError` so the form can show why. Resolves with
   * `codeRequired` for an owner or a browser not yet remembered, which is not
   * signed in until `completeSignIn`. */
  login: (email: string, password: string) => Promise<SignInOutcome>;
  /** The emailed sign-in code (D22), and whether to remember this browser.
   * Rejects with `ApiError`. */
  completeSignIn: (challengeId: string, code: string, remember: boolean) => Promise<void>;
  logout: () => Promise<void>;
  /** Replace the signed-in user with what the server just said.
   *
   * For a screen that changed the account and got the new version back, the
   * top bar carries the name, so it has to hear about it, and re-fetching
   * `/auth/me` to learn what the save already answered would be a second
   * request for an answer in hand. */
  applyUser: (user: User) => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);
