import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { onSessionExpired } from '@/lib/api';
import type { User } from '@/types';
import { AuthContext, type AuthContextValue, type AuthStatus } from './authContext';
import { completeSignIn as sendCode, fetchCurrentUser, fetchSession, signIn, signOut } from './api';

/**
 * Who is signed in, from the API rather than from a flag in the browser.
 *
 * The session is an `HttpOnly` cookie the page cannot read, so there is nothing
 * to restore from storage: on mount this asks the server, which is also the only
 * answer that accounts for a session revoked or expired since the last load.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthStatus>('checking');

  // Session restore. Aborted on unmount so a slow answer cannot set state on a
  // provider that is gone, and so React's development double-mount does not
  // leave the first request running.
  useEffect(() => {
    const controller = new AbortController();

    fetchSession(controller.signal)
      .then((restored) => {
        setUser(restored);
        setStatus(restored ? 'authenticated' : 'signedOut');
      })
      .catch(() => {
        // Every failure reads the same way: no session. If the API is
        // unreachable the app cannot act signed in anyway, the screens that
        // then fail will say so with their own error.
        if (!controller.signal.aborted) setStatus('signedOut');
      });

    return () => controller.abort();
  }, []);

  // The one place a 401 from anywhere lands. A screen never checks for one, so
  // an endpoint added later cannot forget to, see `src/lib/api/client.ts`.
  useEffect(
    () =>
      onSessionExpired(() => {
        setUser(null);
        setStatus('signedOut');
      }),
    [],
  );

  // A second request once there is a cookie, because the cookie is all a
  // sign-in returns. It also proves the cookie was actually kept: if the
  // browser refused it, this answers 401 and the form reports a failure rather
  // than showing a signed-in shell with nothing behind it.
  const becomeSignedIn = useCallback(async () => {
    setUser(await fetchCurrentUser());
    setStatus('authenticated');
  }, []);

  const login = useCallback(
    async (email: string, password: string) => {
      const outcome = await signIn(email, password);
      // An owner, or a browser not yet remembered, has no cookie yet: the code
      // comes first (D22).
      if (!outcome.codeRequired) await becomeSignedIn();
      return outcome;
    },
    [becomeSignedIn],
  );

  const completeSignIn = useCallback(
    async (challengeId: string, code: string, remember: boolean) => {
      await sendCode(challengeId, code, remember);
      await becomeSignedIn();
    },
    [becomeSignedIn],
  );

  const logout = useCallback(async () => {
    try {
      await signOut();
    } finally {
      // Signed out locally whatever the server said. The alternative is a
      // person who pressed "sign out", saw an error, and is still signed in.
      setUser(null);
      setStatus('signedOut');
    }
  }, []);

  // Not a setter handed out raw: this takes a whole `User`, which is what the
  // server answered, so a screen cannot leave the app holding half an account.
  const applyUser = useCallback((updated: User) => setUser(updated), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      status,
      isAuthenticated: status === 'authenticated',
      login,
      completeSignIn,
      logout,
      applyUser,
    }),
    [user, status, login, completeSignIn, logout, applyUser],
  );

  return <AuthContext value={value}>{children}</AuthContext>;
}
