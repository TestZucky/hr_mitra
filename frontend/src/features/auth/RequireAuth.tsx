import { Navigate, Outlet, useLocation } from 'react-router';
import { paths } from '@/routes/paths';
import { AuthPending } from './AuthPending';
import { CountryNotOffered } from './CountryNotOffered';
import { useAuth } from './useAuth';

/**
 * Route guard: sends signed-out visitors to the login page, remembering where
 * they were headed, and shows an HR whose country is not offered yet that we
 * will reach out, instead of the app.
 *
 * **Waits while the session is being checked.** Whether there is a session is a
 * request, so treating "not yet known" as signed out would send a signed-in HR
 * to the login screen on every page refresh, and lose the page they were on.
 */
export function RequireAuth() {
  const { status, user } = useAuth();
  const location = useLocation();

  if (status === 'checking') return <AuthPending />;

  if (status === 'signedOut') {
    return (
      <Navigate to={paths.login} replace state={{ from: location.pathname + location.search }} />
    );
  }
  // Signed up from a country the app does not work in yet (2026-10-11).
  if (user && !user.canUseApp)
    return <CountryNotOffered country={user.country} email={user.email} />;
  return <Outlet />;
}
