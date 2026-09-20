import { Navigate, Outlet, useLocation } from 'react-router';
import { paths } from '@/routes/paths';
import { useAuth } from './useAuth';

/** Route guard: sends signed-out visitors to the login page, remembering where they were headed. */
export function RequireAuth() {
  const { isAuthenticated } = useAuth();
  const location = useLocation();

  if (!isAuthenticated) {
    return <Navigate to={paths.login} replace state={{ from: location.pathname }} />;
  }
  return <Outlet />;
}
