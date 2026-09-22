import { Navigate, Route, Routes } from 'react-router';
import { LoginPage } from '@/features/auth/LoginPage';
import { RequireAuth } from '@/features/auth/RequireAuth';
import { SignupPage } from '@/features/auth/SignupPage';
import { VerifyPage } from '@/features/auth/VerifyPage';
import { CallsPage } from '@/features/calls/CallsPage';
import { CandidateDetailPage } from '@/features/candidates/CandidateDetailPage';
import { CreateJobPage } from '@/features/jobs/CreateJobPage';
import { JobDetailPage } from '@/features/jobs/JobDetailPage';
import { JobsPage } from '@/features/jobs/JobsPage';
import { LandingPage } from '@/features/marketing/LandingPage';
import { ActivityPage } from '@/features/settings/ActivityPage';
import { SettingsPage } from '@/features/settings/SettingsPage';
import { AppLayout } from '@/layouts/AppLayout';
import { paths } from './paths';

export function AppRoutes() {
  return (
    <Routes>
      <Route path={paths.landing} element={<LandingPage />} />
      <Route path={paths.login} element={<LoginPage />} />
      <Route path={paths.signup} element={<SignupPage />} />
      {/* Signed out on purpose: whoever holds the link is whoever got the email. */}
      <Route path={paths.verify} element={<VerifyPage />} />

      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          <Route path={paths.jobs} element={<JobsPage />} />
          <Route path={paths.createJob} element={<CreateJobPage />} />
          <Route path={paths.jobDetail(':jobId')} element={<JobDetailPage />} />
          <Route path={paths.application(':applicationId')} element={<CandidateDetailPage />} />
          <Route path={paths.calls} element={<CallsPage />} />
          <Route path={paths.settings} element={<SettingsPage />} />
          <Route path={paths.activity} element={<ActivityPage />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to={paths.jobs} replace />} />
    </Routes>
  );
}
