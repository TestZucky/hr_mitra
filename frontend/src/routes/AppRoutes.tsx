import { Navigate, Route, Routes } from 'react-router';
import { AdminPage } from '@/features/admin/AdminPage';
import { LoginPage } from '@/features/auth/LoginPage';
import { RequireAuth } from '@/features/auth/RequireAuth';
import { SignupPage } from '@/features/auth/SignupPage';
import { VerifyPage } from '@/features/auth/VerifyPage';
import { CandidateDetailPage } from '@/features/candidates/CandidateDetailPage';
import { CandidatesPage } from '@/features/candidates/CandidatesPage';
import { ArchivedJobsPage } from '@/features/jobs/ArchivedJobsPage';
import { CreateJobPage } from '@/features/jobs/CreateJobPage';
import { JobDetailPage } from '@/features/jobs/JobDetailPage';
import { JobsPage } from '@/features/jobs/JobsPage';
import { LandingPage } from '@/features/marketing/LandingPage';
import { ProfilePage } from '@/features/profile/ProfilePage';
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
          {/* Before the `:jobId` route in the file, though the router ranks a
              static segment above a dynamic one whatever the order. */}
          <Route path={paths.archivedJobs} element={<ArchivedJobsPage />} />
          <Route path={paths.createJob} element={<CreateJobPage />} />
          <Route path={paths.jobDetail(':jobId')} element={<JobDetailPage />} />
          <Route path={paths.candidates} element={<CandidatesPage />} />
          <Route path={paths.application(':applicationId')} element={<CandidateDetailPage />} />
          <Route path={paths.profile} element={<ProfilePage />} />
          <Route path={paths.admin} element={<AdminPage />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to={paths.jobs} replace />} />
    </Routes>
  );
}
