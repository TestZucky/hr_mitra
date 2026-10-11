import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { paths } from '@/routes/paths';
import type { ApplicationSummary, Job } from '@/types';
import { JobDetailPage } from './JobDetailPage';

/**
 * The candidate list's filters, and the counts above it (T20.2).
 *
 * Two things earn a test here. **The counts come from the API**, over the whole
 * opening, they were added up in the browser from one page, which held only
 * while the free allowance was smaller than a page, and a screen showing twenty
 * rows above a total of four hundred is a contradiction.
 *
 * And **the filters live in the address**, so a refresh keeps them and a
 * filtered list is a link somebody can send to themselves. That is also what
 * makes the list the server's answer to what is in the URL, rather than a
 * second copy of the filter state to keep in step.
 */

const {
  fetchJob,
  fetchApplications,
  fetchApplicationStats,
  fetchRequirements,
  archiveJob,
  changeJobStatus,
} = vi.hoisted(() => ({
  fetchJob: vi.fn(),
  fetchApplications: vi.fn(),
  fetchApplicationStats: vi.fn(),
  fetchRequirements: vi.fn(),
  archiveJob: vi.fn(),
  changeJobStatus: vi.fn(),
}));
vi.mock('./api', () => ({
  fetchJob,
  fetchApplications,
  fetchApplicationStats,
  fetchRequirements,
  archiveJob,
  changeJobStatus,
  restoreJob: vi.fn(),
  saveRequirements: vi.fn(),
  uploadCvs: vi.fn(),
}));

const JOB: Job = {
  id: 'job-1',
  title: 'Senior Backend Engineer',
  description: 'Python and PostgreSQL.',
  department: 'Engineering',
  location: 'Pune',
  workMode: 'HYBRID',
  country: 'IN',
  currency: 'INR',
  unofferedCountry: null,
  salaryMin: 1800000,
  salaryMax: 2400000,
  salaryPeriod: 'YEAR',
  experience: '5+ years',
  noticePeriod: '30 days',
  minMatchPercent: 60,
  maxHikePercent: 30,
  aiCallsEnabled: true,
  needsWorkRights: false,
  sponsorsVisa: false,
  jdFileName: null,
  status: 'OPEN',
  requirementsStatus: 'READY',
  reviewedAt: '2026-09-20T10:00:00Z',
  archivedAt: null,
};

function application(overrides: Partial<ApplicationSummary> = {}): ApplicationSummary {
  return {
    id: 'app-1',
    cvFileName: 'priya-sharma-cv.pdf',
    status: 'SCREENED',
    failureReason: null,
    candidateName: 'Priya Sharma',
    candidateEmail: 'priya@example.test',
    candidatePhoneNumber: '+919820000000',
    decision: 'PASS',
    reason: null,
    matchPercent: null,
    ...overrides,
  };
}

function renderPage(query = '', state?: unknown) {
  render(
    <MemoryRouter initialEntries={[{ pathname: paths.jobDetail('job-1'), search: query, state }]}>
      <Routes>
        <Route path={paths.jobDetail(':jobId')} element={<JobDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

/**
 * Answers for **every** call this page can make, cleared and set before each
 * test rather than cleared after one.
 *
 * Two things conspire otherwise. The cards below the list mount only once the
 * job has resolved, which can be *after* the assertion a test was waiting for;
 * and a file's `afterEach` runs **before** the global `cleanup()` that unmounts
 * the tree. So a mock reset in `afterEach` is still reachable by an effect that
 * React flushes while unmounting, it returns `undefined`, and the page dies on
 * `.then` of nothing.
 *
 * It failed about one run in six, and first showed up in CI on a pull request
 * that changed no frontend code at all. Resetting here, before each test,
 * leaves no window in which a mounted tree can meet a mock with no answer.
 *
 * A test that cares about a particular answer overrides it below.
 */
/** Nobody past the AI analysis yet. */
const NO_CALLS = {
  invited: 0,
  attended: 0,
  waiting: 0,
  notAttended: 0,
  callPassed: 0,
  callUnsure: 0,
  callFailed: 0,
  shortlisted: 0,
};

beforeEach(() => {
  for (const mock of [
    fetchJob,
    fetchRequirements,
    fetchApplications,
    fetchApplicationStats,
    archiveJob,
    changeJobStatus,
  ]) {
    mock.mockReset();
  }
  changeJobStatus.mockResolvedValue(JOB);
  archiveJob.mockResolvedValue({ ...JOB, archivedAt: '2026-09-23T10:00:00Z' });
  fetchJob.mockResolvedValue(JOB);
  fetchRequirements.mockResolvedValue({ status: 'READY', requirements: [] });
  fetchApplications.mockResolvedValue({ items: [], nextCursor: null });
  fetchApplicationStats.mockResolvedValue({
    total: 0,
    passed: 0,
    review: 0,
    rejected: 0,
    pending: 0,
    ...NO_CALLS,
  });
});

describe('JobDetailPage', () => {
  it('sends a draft whose form is still to check to its setup page (JD-first)', async () => {
    fetchJob.mockResolvedValue({ ...JOB, status: 'DRAFT', reviewedAt: null });
    render(
      <MemoryRouter initialEntries={[paths.jobDetail('job-1')]}>
        <Routes>
          <Route path={paths.jobDetail(':jobId')} element={<JobDetailPage />} />
          <Route path={paths.jobSetup(':jobId')} element={<p>Setup</p>} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText('Setup')).toBeVisible();
  });

  it('shows counts for the whole opening, not for the page below them', async () => {
    fetchApplications.mockResolvedValue({ items: [application()], nextCursor: 'cursor-1' });
    fetchApplicationStats.mockResolvedValue({
      total: 412,
      passed: 120,
      review: 80,
      rejected: 200,
      pending: 12,
      ...NO_CALLS,
    });

    renderPage();

    // One row on screen, four hundred on the opening, which is the whole
    // reason these are counted by the API now.
    const total = (await screen.findByText('Total applicants')).closest('div');
    expect(within(total as HTMLElement).getByText('412')).toBeVisible();
    const passed = screen.getByText('Passed', { selector: 'dt' }).closest('div');
    expect(within(passed as HTMLElement).getByText('120')).toBeVisible();
    expect(screen.getByText(/waiting for the AI analysis/)).toHaveTextContent('12');
  });

  it('follows candidates past the AI analysis to the shortlist', async () => {
    fetchApplicationStats.mockResolvedValue({
      total: 412,
      passed: 120,
      review: 80,
      rejected: 200,
      pending: 12,
      invited: 90,
      attended: 60,
      waiting: 10,
      notAttended: 20,
      callPassed: 30,
      callUnsure: 5,
      callFailed: 20,
      shortlisted: 28,
    });

    renderPage();

    const funnel = await screen.findByRole('list', { name: 'Candidate funnel' });
    const step = (label: string) =>
      within(within(funnel).getByText(label).closest('li') as HTMLElement);
    expect(step('Sent AI call').getByText('90')).toBeVisible();
    // Under each step, whoever stopped short of it.
    expect(step('AI passed').getByText('200 rejected')).toBeVisible();
    expect(step('AI passed').getByText('80 to review')).toBeVisible();
    expect(step('Took the call').getByText('20 did not attend')).toBeVisible();
    expect(step('Shortlisted').getByText('20 failed the call')).toBeVisible();
    expect(step('Shortlisted').getByText('5 being scored')).toBeVisible();
  });

  it('pages the list, with the opening’s total only while nothing narrows it', async () => {
    fetchApplications.mockResolvedValue({ items: [application()], nextCursor: 'cursor-1' });
    fetchApplicationStats.mockResolvedValue({
      total: 412,
      passed: 120,
      review: 80,
      rejected: 200,
      pending: 12,
      ...NO_CALLS,
    });

    renderPage();

    const pager = await screen.findByRole('navigation', { name: 'Candidate pages' });
    expect(await within(pager).findByText('Showing 1–1 of 412')).toBeVisible();
    expect(within(pager).getByRole('button', { name: /previous/i })).toBeDisabled();
    expect(within(pager).getByRole('button', { name: /next/i })).toBeEnabled();

    // Under a filter the opening's total would be the size of another list.
    await userEvent.click(screen.getByRole('button', { name: 'PASS' }));
    expect(
      await within(await screen.findByRole('navigation', { name: 'Candidate pages' })).findByText(
        'Showing 1–1',
      ),
    ).toBeVisible();
  });

  it('reads its filters out of the address, so a refresh keeps them', async () => {
    fetchApplications.mockResolvedValue({ items: [application()], nextCursor: null });
    fetchApplicationStats.mockResolvedValue({
      total: 1,
      passed: 1,
      review: 0,
      rejected: 0,
      pending: 0,
      ...NO_CALLS,
    });

    // Exactly what a reload hands the page back.
    renderPage('?decision=REVIEW&status=SHORTLISTED&sort=oldest');

    expect(await screen.findByText('Priya Sharma')).toBeVisible();
    expect(fetchApplications).toHaveBeenCalledWith(
      'job-1',
      expect.objectContaining({
        decision: 'REVIEW',
        status: 'SHORTLISTED',
        sort: 'oldest',
      }),
      expect.any(AbortSignal),
    );
    // And the controls show what the address says, rather than defaults beside
    // a list that was filtered.
    expect(screen.getByRole('button', { name: 'REVIEW' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByLabelText('Filter candidates by stage')).toHaveValue('SHORTLISTED');
    expect(screen.getByLabelText('Sort candidates')).toHaveValue('oldest');
  });

  it('ignores a filter value the API would not accept', async () => {
    fetchApplications.mockResolvedValue({ items: [], nextCursor: null });
    fetchApplicationStats.mockResolvedValue({
      total: 0,
      passed: 0,
      review: 0,
      rejected: 0,
      pending: 0,
      ...NO_CALLS,
    });

    // Hand-edited, or a stale link from a version that spelled it differently.
    renderPage('?decision=MAYBE&status=INTERVIEWED');

    expect(await screen.findByText('No candidates yet')).toBeVisible();
    expect(fetchApplications).toHaveBeenCalledWith(
      'job-1',
      expect.objectContaining({ decision: undefined, status: undefined }),
      expect.any(AbortSignal),
    );
  });

  it('puts a chosen filter into the address', async () => {
    fetchApplications.mockResolvedValue({ items: [application()], nextCursor: null });
    fetchApplicationStats.mockResolvedValue({
      total: 1,
      passed: 1,
      review: 0,
      rejected: 0,
      pending: 0,
      ...NO_CALLS,
    });

    renderPage();
    await screen.findByText('Priya Sharma');
    await userEvent.click(screen.getByRole('button', { name: 'REJECT' }));

    // The list is the server's answer to what is in the URL, so the filter has
    // to be written there rather than held beside it.
    await vi.waitFor(() =>
      expect(fetchApplications).toHaveBeenCalledWith(
        'job-1',
        expect.objectContaining({ decision: 'REJECT' }),
        expect.any(AbortSignal),
      ),
    );
  });

  it('names the uploaded files that were not CVs, outside the list', async () => {
    fetchApplications.mockImplementation((_jobId: string, query: { status?: string }) =>
      Promise.resolve({
        items:
          query.status === 'NOT_A_CV'
            ? [
                application({
                  id: 'app-2',
                  cvFileName: 'jd.pdf',
                  status: 'NOT_A_CV',
                  failureReason: 'This looks like a job description, not a CV, so it was skipped.',
                  candidateName: null,
                  decision: null,
                }),
              ]
            : [application()],
        nextCursor: null,
      }),
    );

    renderPage();

    expect(await screen.findByText(/Skipped 1 file that was not a CV/)).toBeVisible();
    expect(screen.getByText('jd.pdf')).toHaveAttribute(
      'title',
      'This looks like a job description, not a CV, so it was skipped.',
    );
    expect(screen.getAllByRole('row')).toHaveLength(2);
  });

  it('tells a filter that matched nothing from an opening with no CVs', async () => {
    fetchApplications.mockResolvedValue({ items: [], nextCursor: null });
    fetchApplicationStats.mockResolvedValue({
      total: 40,
      passed: 10,
      review: 10,
      rejected: 20,
      pending: 0,
      ...NO_CALLS,
    });

    renderPage('?decision=PASS&q=nobody');

    // Only one of those two situations is solved by uploading a CV.
    expect(await screen.findByText('No candidates match these filters')).toBeVisible();
    expect(screen.queryByText('No candidates yet')).not.toBeInTheDocument();
  });

  it('asks before archiving, and says what is being kept rather than lost', async () => {
    // The whole reason archiving can be offered as "delete this job": the CVs
    // survive it. A dialog saying "this cannot be undone" would be frightening
    // and false, and one saying nothing leaves the HR to guess.
    fetchApplicationStats.mockResolvedValue({
      total: 47,
      passed: 12,
      review: 5,
      rejected: 30,
      pending: 0,
      ...NO_CALLS,
    });

    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Archive' }));

    expect(await screen.findByText('Archive this opening?')).toBeVisible();
    expect(screen.getByText('All 47 candidates and their CVs are kept.')).toBeVisible();
    expect(archiveJob).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: 'Archive it' }));

    await vi.waitFor(() => expect(archiveJob).toHaveBeenCalledWith('job-1'));
  });

  it('offers an archived opening its way back, and nothing to upload to', async () => {
    fetchJob.mockResolvedValue({ ...JOB, archivedAt: '2026-09-23T10:00:00Z' });

    renderPage();

    expect(await screen.findByText('This opening is archived')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Restore' })).toBeVisible();
    // The API refuses CVs for an archived opening, so a drop zone here would be
    // a control that cannot work.
    expect(
      screen.getByText('This opening is archived. Restore it to send more CVs.'),
    ).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Archive' })).not.toBeInTheDocument();
  });

  it('asks to review carefully, then publishes a draft and asks for the job again', async () => {
    fetchJob.mockResolvedValue({ ...JOB, status: 'DRAFT' });

    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Publish' }));
    // Published, the summary is fixed (2026-10-02): said before, not after.
    const confirm = await screen.findByRole('dialog', {
      name: 'Ready to publish?',
    });
    expect(within(confirm).getByText(/requirements lock/)).toBeVisible();
    expect(changeJobStatus).not.toHaveBeenCalled();
    await userEvent.click(within(confirm).getByRole('button', { name: 'Publish' }));

    await vi.waitFor(() => expect(changeJobStatus).toHaveBeenCalledWith('job-1', 'OPEN'));
    // The badge, the upload card and the requirements all read the status from
    // the job, so the page asks for it rather than patching one of them.
    await vi.waitFor(() => expect(fetchJob).toHaveBeenCalledTimes(2));
  });

  it('asks before closing, because closing cannot be undone', async () => {
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Close' }));

    expect(await screen.findByText('Close this opening?')).toBeVisible();
    expect(screen.getByText(/cannot be undone/)).toBeVisible();
    expect(changeJobStatus).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: 'Close it' }));

    await vi.waitFor(() => expect(changeJobStatus).toHaveBeenCalledWith('job-1', 'CLOSED'));
  });

  it('offers pausing an opening that is recruiting, not publishing it', async () => {
    renderPage();

    expect(await screen.findByText('Actively recruiting')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Pause' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Close' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Publish' })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Pause' }));

    // Asked first: candidates holding a link are told hiring is paused.
    expect(await screen.findByText('Pause this opening?')).toBeVisible();
    expect(changeJobStatus).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Pause it' }));

    await vi.waitFor(() => expect(changeJobStatus).toHaveBeenCalledWith('job-1', 'HOLD'));
  });

  it('says before closing how many unused interview links stop working', async () => {
    fetchApplicationStats.mockResolvedValue({
      total: 10,
      passed: 3,
      review: 0,
      rejected: 7,
      pending: 0,
      ...NO_CALLS,
      invited: 3,
      waiting: 2,
    });

    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Close' }));

    const dialog = await screen.findByRole('dialog', { name: 'Close this opening?' });
    await vi.waitFor(() =>
      expect(dialog).toHaveTextContent(
        '2 unused interview links stop working; candidates are not emailed.',
      ),
    );
  });

  it('offers resuming a paused opening', async () => {
    fetchJob.mockResolvedValue({ ...JOB, status: 'HOLD' });

    renderPage();

    expect(await screen.findByText('Recruitment paused')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Resume' }));

    await vi.waitFor(() => expect(changeJobStatus).toHaveBeenCalledWith('job-1', 'OPEN'));
  });

  it('offers neither once the opening is closed', async () => {
    fetchJob.mockResolvedValue({ ...JOB, status: 'CLOSED' });

    renderPage();

    expect(await screen.findByRole('button', { name: 'Archive' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Publish' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Close' })).not.toBeInTheDocument();
  });

  it('shows a draft its summary and no way to send CVs', async () => {
    fetchJob.mockResolvedValue({ ...JOB, status: 'DRAFT' });

    renderPage();

    expect(await screen.findByText('Not taking CVs yet')).toBeVisible();
    // A draft refuses CVs, so there is no drop zone to offer and no list of
    // candidates it cannot have.
    expect(screen.queryByLabelText(/choose cvs/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it('opens the review straight after creating, and publishes from it', async () => {
    fetchJob.mockResolvedValue({ ...JOB, status: 'DRAFT' });
    fetchRequirements.mockResolvedValue({ status: 'READY', requirements: [] });

    renderPage('', { review: true });

    const dialog = await screen.findByRole('dialog', { name: 'Review and publish' });
    const publish = within(dialog).getByRole('button', { name: 'Publish' });
    await vi.waitFor(() => expect(publish).toBeEnabled());
    await userEvent.click(publish);
    const confirm = await screen.findByRole('dialog', {
      name: 'Ready to publish?',
    });
    await userEvent.click(within(confirm).getByRole('button', { name: 'Publish' }));

    await vi.waitFor(() => expect(changeJobStatus).toHaveBeenCalledWith('job-1', 'OPEN'));
  });

  it('holds Publish back while the description is still being read', async () => {
    // Publishing now would screen the first CVs against an empty list.
    fetchJob.mockResolvedValue({ ...JOB, status: 'DRAFT' });
    fetchRequirements.mockResolvedValue({ status: 'PENDING', requirements: [] });

    renderPage('', { review: true });

    const dialog = await screen.findByRole('dialog', { name: 'Review and publish' });
    expect(
      await within(dialog).findByRole('button', { name: /reading the description/i }),
    ).toBeDisabled();
  });

  it('asks for an open opening’s requirements once, when its details are opened', async () => {
    renderPage();

    await screen.findByRole('button', { name: 'REVIEW' });
    // The candidates are the tab a page opens on; the requirements wait for theirs.
    expect(fetchRequirements).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('tab', { name: 'Job details' }));
    expect(fetchRequirements).toHaveBeenCalledTimes(1);
  });

  it('does not open the review for somebody coming back to a draft', async () => {
    fetchJob.mockResolvedValue({ ...JOB, status: 'DRAFT' });

    renderPage();

    await screen.findByText('Not taking CVs yet');
    expect(screen.queryByRole('dialog', { name: 'Review and publish' })).not.toBeInTheDocument();
  });

  it('offers no search box, and says what the stage dropdown filters', async () => {
    renderPage();

    await screen.findByRole('button', { name: 'REVIEW' });
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    // A visible label, and a default that names what it is choosing.
    expect(screen.getByText('Stage')).toBeVisible();
    expect(screen.getByLabelText('Filter candidates by stage')).toHaveDisplayValue('All stages');
  });
});
