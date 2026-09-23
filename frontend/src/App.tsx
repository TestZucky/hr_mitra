import { BrowserRouter } from 'react-router';
import { AppErrorBoundary } from '@/components/AppErrorBoundary';
import { AuthProvider } from '@/features/auth/AuthProvider';
import { AppRoutes } from '@/routes/AppRoutes';

/**
 * Outside the router, deliberately: a crash while resolving a route, or in the
 * provider itself, has to be caught by something — and a boundary inside the
 * router would unmount with the tree it is trying to stand in for.
 */
export default function App() {
  return (
    <AppErrorBoundary>
      <BrowserRouter>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </BrowserRouter>
    </AppErrorBoundary>
  );
}
