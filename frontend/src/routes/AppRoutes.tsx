import { lazy, Suspense } from 'react';
import { Route, Routes } from 'react-router';
import { ForgotPasswordPage } from '@/features/auth/ForgotPasswordPage';
import { LoginPage } from '@/features/auth/LoginPage';
import { RequireAuth } from '@/features/auth/RequireAuth';
import { SignupPage } from '@/features/auth/SignupPage';
import { AboutPage } from '@/features/legal/AboutPage';
import { ContactPage } from '@/features/legal/ContactPage';
import { NotFoundPage } from '@/features/legal/NotFoundPage';
import { PrivacyPage } from '@/features/legal/PrivacyPage';
import { RefundsPage } from '@/features/legal/RefundsPage';
import { TermsPage } from '@/features/legal/TermsPage';
import { LandingPage } from '@/features/marketing/LandingPage';
import { UseCasePage } from '@/features/marketing/UseCasePage';
import { USE_CASES } from '@/features/marketing/useCases';
import { AuthPending } from '@/features/auth/AuthPending';
import { GuidePage } from '@/features/guides/GuidePage';
import { GuidesIndexPage } from '@/features/guides/GuidesIndexPage';
import { GUIDES } from '@/features/guides/guides';
import { paths } from './paths';

/*
 * The signed-in app and the candidate's interview page, each downloaded when
 * it is first opened (2026-10-04). The public pages are the ones search
 * engines time and most visitors see, and they were loading every screen of
 * the app with them: jobs, candidates, the interview call, the admin view.
 */
const AppLayout = lazy(() => import('@/layouts/AppLayout').then((m) => ({ default: m.AppLayout })));
const OverviewPage = lazy(() =>
  import('@/features/overview/OverviewPage').then((m) => ({ default: m.OverviewPage })),
);
const JobsPage = lazy(() =>
  import('@/features/jobs/JobsPage').then((m) => ({ default: m.JobsPage })),
);
const ArchivedJobsPage = lazy(() =>
  import('@/features/jobs/ArchivedJobsPage').then((m) => ({ default: m.ArchivedJobsPage })),
);
const CreateJobPage = lazy(() =>
  import('@/features/jobs/CreateJobPage').then((m) => ({ default: m.CreateJobPage })),
);
const JobDetailPage = lazy(() =>
  import('@/features/jobs/JobDetailPage').then((m) => ({ default: m.JobDetailPage })),
);
const JobSetupPage = lazy(() =>
  import('@/features/jobs/JobSetupPage').then((m) => ({ default: m.JobSetupPage })),
);
const CandidatesPage = lazy(() =>
  import('@/features/candidates/CandidatesPage').then((m) => ({ default: m.CandidatesPage })),
);
const CandidateDetailPage = lazy(() =>
  import('@/features/candidates/CandidateDetailPage').then((m) => ({
    default: m.CandidateDetailPage,
  })),
);
const ProfilePage = lazy(() =>
  import('@/features/profile/ProfilePage').then((m) => ({ default: m.ProfilePage })),
);
const AdminPage = lazy(() =>
  import('@/features/admin/AdminPage').then((m) => ({ default: m.AdminPage })),
);
const InterviewPage = lazy(() =>
  import('@/features/interview/InterviewPage').then((m) => ({ default: m.InterviewPage })),
);

export function AppRoutes() {
  return (
    // While a screen's code is on its way: the same brand mark as the
    // session check, so opening the app looks as it always did.
    <Suspense fallback={<AuthPending />}>
      <Routes>
        <Route path={paths.landing} element={<LandingPage />} />
        <Route path={paths.login} element={<LoginPage />} />
        <Route path={paths.signup} element={<SignupPage />} />
        <Route path={paths.forgotPassword} element={<ForgotPasswordPage />} />
        <Route path={paths.privacy} element={<PrivacyPage />} />
        <Route path={paths.terms} element={<TermsPage />} />
        <Route path={paths.refunds} element={<RefundsPage />} />
        <Route path={paths.contact} element={<ContactPage />} />
        <Route path={paths.about} element={<AboutPage />} />
        {USE_CASES.map((useCase) => (
          <Route
            key={useCase.path}
            path={useCase.path}
            element={<UseCasePage useCase={useCase} />}
          />
        ))}
        <Route path={paths.guides} element={<GuidesIndexPage />} />
        {GUIDES.map((guide) => (
          <Route key={guide.path} path={guide.path} element={<GuidePage guide={guide} />} />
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
            <Route path={paths.jobSetup(':jobId')} element={<JobSetupPage />} />
            <Route path={paths.candidates} element={<CandidatesPage />} />
            <Route path={paths.application(':applicationId')} element={<CandidateDetailPage />} />
            <Route path={paths.profile} element={<ProfilePage />} />
            <Route path={paths.admin} element={<AdminPage />} />
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  );
}
