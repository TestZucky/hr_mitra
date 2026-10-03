import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import type { ApplicationDetail, ScreeningRun } from '@/types';
import { CandidateDetailPage } from './CandidateDetailPage';

/**
 * The candidate page, on what the API actually sends.
 *
 * Every state here is one a real CV passes through, and the page has to be
 * honest in all of them: a CV nobody has read yet has no name and no
 * screening, one that could not be read never will have, and a link that
 * belongs to another account has to say so rather than redirect somewhere and
 * leave the HR wondering what they clicked.
 */

const { fetchApplication, fetchCvDownload, decide, retryScreening, fetchInterview } = vi.hoisted(
  () => ({
    fetchInterview: vi.fn().mockResolvedValue(null),
    retryScreening: vi.fn(),
    fetchApplication: vi.fn(),
    fetchCvDownload: vi.fn(),
    decide: vi.fn(),
  }),
);
vi.mock('./api', () => ({
  fetchApplication,
  fetchCvDownload,
  decide,
  retryScreening,
  fetchInterview,
  resendInterview: vi.fn(),
  interviewRecordingUrl: () => '',
  interviewPhotoUrl: (id: string, index: number) => `/applications/${id}/interview/photos/${index}`,
}));
vi.mock('@/features/plan/api', () => ({
  fetchFreePlan: () =>
    Promise.resolve({
      cvs: { used: 0, allowance: 50 },
      jobs: { used: 0, allowance: 5 },
      aiPhoneScreens: { used: 0, allowance: 5 },
    }),
}));

function run(overrides: Partial<ScreeningRun> = {}): ScreeningRun {
  return {
    matchPercent: null,
    id: 'screening-1',
    decision: 'REVIEW',
    matchedRequirements: [{ label: 'Python', evidence: 'Built services in Python for four years' }],
    missingRequirements: [],
    uncertainRequirements: [{ label: 'Kubernetes', evidence: null }],
    reason: 'Python is clearly evidenced; the CV does not say enough about Kubernetes.',
    modelName: 'gpt-5.4-mini',
    promptVersion: 'v1',
    createdAt: '2026-09-22T10:00:00Z',
    ...overrides,
  };
}

function detail(overrides: Partial<ApplicationDetail> = {}): ApplicationDetail {
  return {
    id: 'app-1',
    job: { id: 'job-1', title: 'Senior Backend Engineer' },
    cvFileName: 'priya-sharma-cv.pdf',
    status: 'SCREENED',
    failureReason: null,
    overriddenAt: null,
    updatedAt: '2026-09-22T10:00:00Z',
    candidateName: 'Priya Sharma',
    candidateEmail: 'priya@example.test',
    candidatePhoneNumber: '+919820000000',
    candidate: {
      currentRole: 'Backend Engineer',
      location: 'Pune',
      totalExperienceYears: 6.083333333333333,
      skills: ['Python', 'FastAPI'],
    },
    screening: run(),
    history: [run()],
    prescreenQuestions: null,
    ...overrides,
  };
}

function renderPage() {
  render(
    <MemoryRouter initialEntries={[paths.application('app-1')]}>
      <Routes>
        <Route path={paths.application(':applicationId')} element={<CandidateDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => {
  fetchApplication.mockReset();
  fetchCvDownload.mockReset();
  decide.mockReset();
});

describe('CandidateDetailPage', () => {
  it('shows the candidate, the screening and the way back to the opening', async () => {
    fetchApplication.mockResolvedValue(
      detail({
        prescreenQuestions: [
          { category: 'TECHNICAL', text: 'Walk me through the last Python service you ran.' },
        ],
      }),
    );

    renderPage();
    expect(screen.getByText('Loading candidate…')).toBeVisible();

    const name = await screen.findByRole('heading', { name: 'Priya Sharma' });
    expect(name).toBeVisible();
    // The verdict right after the name (T39.5), not heading a card below.
    expect(within(name.parentElement as HTMLElement).getByText('REVIEW')).toBeVisible();
    // In the contact card, as links that email and dial.
    const contact = screen
      .getByRole('heading', { name: 'Contact' })
      .closest('.rounded-md') as HTMLElement;
    expect(within(contact).getByRole('link', { name: 'priya@example.test' })).toHaveAttribute(
      'href',
      'mailto:priya@example.test',
    );
    expect(within(contact).getByRole('link', { name: '+919820000000' })).toHaveAttribute(
      'href',
      'tel:+919820000000',
    );
    expect(screen.getByText('Pune')).toBeVisible();
    // The model answers with the arithmetic it did, this is a figure a real
    // CV produced, and printing it whole would claim a precision nobody has.
    expect(screen.getByText('6.1 years')).toBeVisible();
    // No reason sentence: the met / not-met lists are the reason (T39.5).
    expect(
      screen.queryByText(
        'Python is clearly evidenced; the CV does not say enough about Kubernetes.',
      ),
    ).not.toBeInTheDocument();
    // The overview digests the findings; the tab has each with its evidence.
    expect(screen.getByRole('heading', { name: 'Key strengths' })).toBeVisible();
    await userEvent.click(screen.getByRole('tab', { name: 'CV screening' }));
    // The quote behind a match, which is what makes a tick checkable (T17.2),
    // one click away.
    await userEvent.click(screen.getByRole('button', { name: /Python/ }));
    expect(screen.getByText('Built services in Python for four years')).toBeVisible();
    // Questions for the first call, in place of "What to check".
    await userEvent.click(screen.getByRole('tab', { name: 'Pre-screen questions' }));
    expect(
      await screen.findByText('Walk me through the last Python service you ran.'),
    ).toBeVisible();
    expect(screen.queryByText('What to check')).not.toBeInTheDocument();
    // The opening comes back with the candidate, so the page can link to it
    // without a second request or a second id in the address.
    expect(screen.getAllByRole('link', { name: 'Senior Backend Engineer' }).length).toBeGreaterThan(
      0,
    );
  });

  it('names an unread CV by its file, and says the screening is still running', async () => {
    fetchApplication.mockResolvedValue(
      detail({
        status: 'PROCESSING',
        candidateName: null,
        candidateEmail: null,
        candidatePhoneNumber: null,
        screening: null,
        history: [],
        candidate: {
          currentRole: null,
          location: null,
          totalExperienceYears: null,
          skills: [],
        },
      }),
    );

    renderPage();

    // The file is the only handle the HR has until a model has read it.
    expect(await screen.findByRole('heading', { name: 'priya-sharma-cv.pdf' })).toBeVisible();
    expect(screen.getByText('No contact details were found in the CV.')).toBeVisible();
    expect(screen.getByText('Screening in progress')).toBeVisible();
    expect(screen.getAllByText('Not stated').length).toBeGreaterThan(0);
    // Nothing to write questions from until the screening has finished,
    // and nothing to decide from either.
    expect(screen.queryByText('Pre-screening questions')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /move to interview/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^reject/i })).not.toBeInTheDocument();
  });

  it('explains a CV that could not be read instead of saying it is still being screened', async () => {
    fetchApplication.mockResolvedValue(
      detail({
        status: 'FAILED',
        failureReason: 'This PDF has no text in it. It may be a scan.',
        screening: null,
        history: [],
      }),
    );

    renderPage();

    expect(await screen.findByText('This CV could not be read')).toBeVisible();
    expect(screen.getByText('This PDF has no text in it. It may be a scan.')).toBeVisible();
    // The screening card's empty state would be a lie that never resolves.
    expect(screen.queryByText('Screening in progress')).not.toBeInTheDocument();
    // The file is still there to read by hand, and the one button that
    // offers it is at the top, not under three panels about a CV nothing
    // could read.
    expect(screen.getByRole('button', { name: /^Download / })).toBeVisible();
  });

  it('offers to run the AI analysis again on a CV that could not be read', async () => {
    fetchApplication
      .mockResolvedValueOnce(
        detail({ status: 'FAILED', failureReason: 'The model did not answer.', screening: null }),
      )
      .mockResolvedValue(detail({ status: 'UPLOADED', failureReason: null, screening: null }));
    retryScreening.mockResolvedValue({});

    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Retry AI analysis' }));

    expect(retryScreening).toHaveBeenCalledWith(detail().id);
    // Back in the queue, which the page shows by asking again rather than
    // guessing at what the retry changed.
    expect(await screen.findByText('Screening in progress')).toBeVisible();
    expect(screen.queryByText('This CV could not be read')).not.toBeInTheDocument();
  });

  it('keeps every screening the CV has had, and says what produced each', async () => {
    fetchApplication.mockResolvedValue(
      detail({
        screening: run({ id: 'screening-2', decision: 'PASS', reason: 'Meets every requirement.' }),
        history: [
          run({ id: 'screening-2', decision: 'PASS', reason: 'Meets every requirement.' }),
          run({
            id: 'screening-1',
            decision: 'REJECT',
            reason: 'Short of the minimum experience.',
          }),
        ],
      }),
    );

    renderPage();

    // An HR who remembers a REJECT and now sees a PASS can see why.
    await userEvent.click(await screen.findByRole('tab', { name: 'History' }));
    expect(screen.getByText('Earlier screenings')).toBeVisible();
    expect(screen.getByText('Short of the minimum experience.')).toBeVisible();
    expect(screen.getByText('gpt-5.4-mini · v1')).toBeVisible();
  });

  it('leaves the history out when there is only the one screening', async () => {
    fetchApplication.mockResolvedValue(detail());

    renderPage();

    expect(await screen.findByRole('heading', { name: 'Priya Sharma' })).toBeVisible();
    expect(screen.queryByRole('tab', { name: 'History' })).not.toBeInTheDocument();
  });

  it('shows a decision the moment it is made, without asking again', async () => {
    fetchApplication.mockResolvedValue(detail());
    decide.mockResolvedValue(
      detail({ status: 'TELEPHONIC_ROUND', updatedAt: '2026-09-22T11:00:00Z' }),
    );

    renderPage();
    await screen.findByRole('heading', { name: 'Priya Sharma' });
    await userEvent.click(screen.getByRole('button', { name: /move to telephonic round/i }));

    // The badge beside the name, the interview section below has the same words.
    const name = screen.getByRole('heading', { name: 'Priya Sharma' });
    expect(
      await within(name.parentElement as HTMLElement).findByText('Telephonic round'),
    ).toBeVisible();
    // And the step from there, which is the only one left to offer.
    expect(screen.getByRole('button', { name: /^shortlist/i })).toBeVisible();
    // The decision answers with the whole application, so asking again would
    // only leave a moment showing the verdict that was just replaced.
    expect(fetchApplication).toHaveBeenCalledTimes(1);
  });

  it('keeps the conflict message while it reloads what the other tab left', async () => {
    fetchApplication.mockResolvedValueOnce(detail());
    decide.mockRejectedValue(
      new ApiError({
        status: 409,
        code: 'STALE_APPLICATION',
        message:
          'Someone else already updated this candidate. Reload to see where they are now, and decide again.',
      }),
    );
    // Held open on purpose: the window between the refusal and the answer is
    // exactly where a page that blanks itself throws the message away.
    let landed!: (application: ApplicationDetail) => void;
    fetchApplication.mockImplementationOnce(
      () => new Promise<ApplicationDetail>((resolve) => (landed = resolve)),
    );

    renderPage();
    await screen.findByRole('heading', { name: 'Priya Sharma' });
    await userEvent.click(screen.getByRole('button', { name: /^reject/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Someone else already updated this candidate.',
    );
    // Mid-reload: the candidate is still there and the page has not blanked.
    expect(screen.queryByText('Loading candidate…')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Priya Sharma' })).toBeVisible();

    // What the other tab left behind arrives underneath the message, here a
    // fresh screening, so there is still a decision to make. (Had the other
    // tab decided, the buttons and this message would go with it, and the
    // badge beside the name would say what happened.)
    await act(async () => landed(detail({ updatedAt: '2026-09-25T10:00:00Z' })));

    expect(screen.getByRole('button', { name: /move to telephonic round/i })).toBeEnabled();
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Someone else already updated this candidate.',
    );
  });

  it('shows where the candidate has got to beside the name, and no buttons at the last step', async () => {
    fetchApplication.mockResolvedValue(detail({ status: 'SHORTLISTED' }));

    renderPage();

    const name = await screen.findByRole('heading', { name: 'Priya Sharma' });
    const badges = within(name.parentElement as HTMLElement);
    expect(badges.getByText('Shortlisted')).toBeVisible();
    // The engine said REVIEW; once the candidate has moved on, that is not the status.
    expect(badges.queryByText('REVIEW')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /move to/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^reject/i })).not.toBeInTheDocument();
  });

  it('shows the photos from the AI interview beside the CV details', async () => {
    fetchApplication.mockResolvedValue(detail({ status: 'SHORTLISTED' }));
    fetchInterview.mockResolvedValueOnce({
      id: 'int-1',
      status: 'COMPLETED',
      awaitingResult: false,
      createdAt: '2026-09-26T10:00:00Z',
      emailSentAt: '2026-09-26T10:00:00Z',
      expiresAt: '2026-10-06T10:00:00Z',
      attempts: 1,
      completedAt: '2026-09-27T10:00:00Z',
      hasRecording: true,
      photoCount: 3,
      questions: [],
      answers: [],
      summary: null,
      notes: null,
      narrative: null,
      highlights: null,
      followUps: null,
      result: 'PASS',
    });

    renderPage();

    const photos = await screen.findAllByRole('img', { name: /from the AI interview/ });
    expect(photos).toHaveLength(3);
    expect(photos[0]).toHaveAttribute('src', '/applications/app-1/interview/photos/0');
  });

  it('says a candidate is not here rather than redirecting somewhere else', async () => {
    fetchApplication.mockRejectedValue(
      new ApiError({ status: 404, code: 'NOT_FOUND', message: 'No such application.' }),
    );

    renderPage();

    expect(await screen.findByText('That candidate is not here')).toBeVisible();
    // Nothing to retry: the API answers the same for another account's CV and
    // for one that never existed.
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument();
    // Both the chrome's arrow and the call to action underneath, as on the
    // job page: what matters is that there is a way back from a dead link.
    expect(screen.getAllByRole('link', { name: 'Back to jobs' }).length).toBeGreaterThan(0);
  });

  it('offers a retry when the request failed for a reason that might not last', async () => {
    fetchApplication.mockRejectedValue(
      new ApiError({
        status: 0,
        code: 'NETWORK_FAILURE',
        message: 'Could not reach the server. Check your connection and try again.',
        traceId: 'trace-1',
      }),
    );

    renderPage();

    expect(await screen.findByText('Could not load this candidate')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible();
    expect(screen.getByText('trace-1')).toBeVisible();
  });
});
