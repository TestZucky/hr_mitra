import { BrowserRouter } from 'react-router';
import { AuthProvider } from '@/features/auth/AuthProvider';
import { JobsProvider } from '@/features/jobs/JobsProvider';
import { AppRoutes } from '@/routes/AppRoutes';

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <JobsProvider>
          <AppRoutes />
        </JobsProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
