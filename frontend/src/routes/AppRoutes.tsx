import { Route, Routes } from 'react-router';
import { AdminPage } from '@/features/admin/AdminPage';
import { ForgotPasswordPage } from '@/features/auth/ForgotPasswordPage';
import { LoginPage } from '@/features/auth/LoginPage';
import { RequireAuth } from '@/features/auth/RequireAuth';
import { InterviewPage } from '@/features/interview/InterviewPage';
import { SignupPage } from '@/features/auth/SignupPage';
import { CandidateDetailPage } from '@/features/candidates/CandidateDetailPage';
import { CandidatesPage } from '@/features/candidates/CandidatesPage';
import { ArchivedJobsPage } from '@/features/jobs/ArchivedJobsPage';
import { CreateJobPage } from '@/features/jobs/CreateJobPage';
import { JobDetailPage } from '@/features/jobs/JobDetailPage';
import { JobsPage } from '@/features/jobs/JobsPage';
import { ContactPage } from '@/features/legal/ContactPage';
import { NotFoundPage } from '@/features/legal/NotFoundPage';
import { PrivacyPage } from '@/features/legal/PrivacyPage';
import { RefundsPage } from '@/features/legal/RefundsPage';
import { TermsPage } from '@/features/legal/TermsPage';
import { LandingPage } from '@/features/marketing/LandingPage';
import { UseCasePage } from '@/features/marketing/UseCasePage';
import { USE_CASES } from '@/features/marketing/useCases';
import { OverviewPage } from '@/features/overview/OverviewPage';
import { ProfilePage } from '@/features/profile/ProfilePage';
import { AppLayout } from '@/layouts/AppLayout';
import { paths } from './paths';

export function AppRoutes() {
  return (
    <Routes>
      <Route path={paths.landing} element={<LandingPage />} />
      <Route path={paths.login} element={<LoginPage />} />
      <Route path={paths.signup} element={<SignupPage />} />
      <Route path={paths.forgotPassword} element={<ForgotPasswordPage />} />
      <Route path={paths.privacy} element={<PrivacyPage />} />
      <Route path={paths.terms} element={<TermsPage />} />
      <Route path={paths.refunds} element={<RefundsPage />} />
      <Route path={paths.contact} element={<ContactPage />} />
      {USE_CASES.map((useCase) => (
        <Route key={useCase.path} path={useCase.path} element={<UseCasePage useCase={useCase} />} />
      ))}
      {/* Public: the link's token is the candidate's only credential (D21). */}
      <Route path={paths.interview(':token')} element={<InterviewPage />} />

      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          <Route path={paths.overview} element={<OverviewPage />} />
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

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
