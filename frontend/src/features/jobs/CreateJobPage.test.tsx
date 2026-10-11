import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import type * as ReactRouter from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import type { Job } from '@/types';
import { CreateJobPage } from './CreateJobPage';
import { OpeningForm } from './components/OpeningForm';

/**
 * The opening's whole form, for what it decides: what it sends, where a
 * refusal is shown, and, the one worth arguing about, what happens when the
 * opening saves and the file does not. Since JD-first (2026-10-05) a new
 * opening starts from its JD on `/jobs/new`, and this form is Duplicate's
 * and a draft's review (`JobSetupPage.test.tsx`); it is tested on its own.
 */

const { createJob, createDraft, uploadJd, fetchFreePlan, fetchJob } = vi.hoisted(() => ({
  createJob: vi.fn(),
  createDraft: vi.fn(),
  uploadJd: vi.fn(),
  fetchFreePlan: vi.fn(),
  fetchJob: vi.fn(),
}));
vi.mock('./api', () => ({ createJob, createDraft, uploadJd, fetchJob }));
vi.mock('@/features/plan/api', () => ({ fetchFreePlan }));

function freePlan(jobsUsed: number) {
  return {
    cvs: { used: 0, allowance: 50 },
    jobs: { used: jobsUsed, allowance: 5 },
    aiPhoneScreens: { used: 0, allowance: 5 },
  };
}

const navigate = vi.fn();
vi.mock('react-router', async () => ({
  ...(await vi.importActual<typeof ReactRouter>('react-router')),
  useNavigate: () => navigate,
}));

const SAVED: Job = {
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
  experience: null,
  noticePeriod: '30 days',
  minMatchPercent: 60,
  maxHikePercent: 30,
  aiCallsEnabled: true,
  needsWorkRights: false,
  sponsorsVisa: false,
  jdFileName: null,
  status: 'DRAFT',
  requirementsStatus: 'PENDING',
  reviewedAt: '2026-09-20T10:00:00Z',
  archivedAt: null,
};

beforeEach(() => fetchFreePlan.mockResolvedValue(freePlan(0)));
afterEach(() => {
  fetchFreePlan.mockReset();
  createJob.mockReset();
  uploadJd.mockReset();
  navigate.mockReset();
  fetchJob.mockReset();
  createDraft.mockReset();
});

function renderForm() {
  render(
    <MemoryRouter initialEntries={[paths.createJob]}>
      <OpeningForm submitLabel="Save as draft" cancelTo={paths.jobs} />
    </MemoryRouter>,
  );
}

function renderPage() {
  render(
    <MemoryRouter initialEntries={[paths.createJob]}>
      <CreateJobPage />
    </MemoryRouter>,
  );
}

/** The launch plays before the list appears, so anything asserting on the
 * navigation has to outlast it. */
const AFTER_LAUNCH = { timeout: 4000 };

/**
 * Fill the form and press the button.
 *
 * **A file or the pasted text, never both.** They are alternatives now, the
 * one in use disables the other, so a helper that did both would be arranging
 * a state the form deliberately cannot reach.
 */
async function pickWorkMode(mode: string) {
  const user = userEvent.setup();
  await user.click(screen.getByRole('combobox', { name: /work mode/i }));
  await user.click(screen.getByRole('option', { name: mode }));
}

async function fillAndSubmit({
  file,
  salaryFrom = '18',
  salaryTo = '24',
}: { file?: File; salaryFrom?: string; salaryTo?: string } = {}) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText(/job title/i), 'Senior Backend Engineer');
  await user.type(screen.getByLabelText(/department/i), 'Engineering');
  await pickWorkMode('Hybrid');
  await user.type(screen.getByLabelText(/city or town/i), 'Indore');
  await user.type(screen.getByLabelText(/salary from/i), salaryFrom);
  await user.type(screen.getByLabelText(/salary to/i), salaryTo);
  if (file) {
    await user.upload(screen.getByLabelText(/job description document/i), file);
  } else {
    await user.type(screen.getByLabelText(/^job description$/i), 'Python and PostgreSQL.');
  }
  await user.click(screen.getByRole('button', { name: /save as draft/i }));
}

const A_PDF = () => new File(['%PDF-1.7'], 'jd.pdf', { type: 'application/pdf' });

describe('CreateJobPage', () => {
  it('starts a new opening from its job description (JD-first)', async () => {
    createDraft.mockResolvedValue({ ...SAVED, reviewedAt: null });
    render(
      <MemoryRouter initialEntries={[paths.createJob]}>
        <CreateJobPage />
      </MemoryRouter>,
    );
    const user = userEvent.setup();

    // No form yet: the JD fills it in.
    expect(screen.queryByLabelText(/job title/i)).toBeNull();
    await user.type(screen.getByLabelText(/^job description$/i), 'Home cook in Baner, Pune.');
    await user.click(screen.getByRole('button', { name: /continue/i }));

    await waitFor(() =>
      expect(createDraft).toHaveBeenCalledWith({ description: 'Home cook in Baner, Pune.' }),
    );
    expect(navigate).toHaveBeenCalledWith(paths.jobSetup(SAVED.id));
    expect(createJob).not.toHaveBeenCalled();
  });

  it('fills the form from the opening being duplicated', async () => {
    fetchJob.mockResolvedValue({
      ...SAVED,
      location: 'Pune, India',
      experience: '2-4 years',
      aiCallsEnabled: false,
    });
    createJob.mockResolvedValue(SAVED);
    render(
      <MemoryRouter initialEntries={[`${paths.createJob}?from=job-1`]}>
        <CreateJobPage />
      </MemoryRouter>,
    );

    expect(await screen.findByRole('heading', { name: 'Duplicate an opening' })).toBeVisible();
    expect(screen.getByLabelText(/job title/i)).toHaveValue('Senior Backend Engineer');
    expect(screen.getByLabelText(/city or town/i)).toHaveValue('Pune');
    expect(screen.getByLabelText(/salary from/i)).toHaveValue('18');
    expect(screen.getByLabelText(/experience from/i)).toHaveValue('2');
    expect(screen.getByLabelText(/experience to/i)).toHaveValue('4');
    expect(screen.getByLabelText(/^job description$/i)).toHaveValue('Python and PostgreSQL.');
    expect(screen.getByRole('switch', { name: 'AI phone screen' })).not.toBeChecked();

    await userEvent.click(screen.getByRole('button', { name: /save as draft/i }));
    await waitFor(() => expect(createJob).toHaveBeenCalledTimes(1));
    expect(createJob.mock.calls[0][0]).toMatchObject({
      title: 'Senior Backend Engineer',
      location: 'Pune, India',
      experience: '2-4 years',
      aiCallsEnabled: false,
    });
  });

  it('asks about a visa only once the role needs the right to work there', async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();
    const user = userEvent.setup();

    expect(screen.queryByRole('switch', { name: /sponsor a visa/i })).toBeNull();
    await user.click(
      screen.getByRole('switch', { name: 'Candidates must be allowed to work in India' }),
    );
    await user.click(screen.getByRole('switch', { name: /sponsor a visa/i }));
    await fillAndSubmit();

    await waitFor(() => expect(createJob).toHaveBeenCalledTimes(1));
    expect(createJob.mock.calls[0][0]).toMatchObject({ needsWorkRights: true, sponsorsVisa: true });
  });

  it('sends what was typed, and leaves the empty optional fields out', async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();

    await fillAndSubmit();

    await waitFor(() => expect(createJob).toHaveBeenCalled());
    const sent = createJob.mock.calls[0][0];
    expect(sent).toMatchObject({
      title: 'Senior Backend Engineer',
      department: 'Engineering',
      description: 'Python and PostgreSQL.',
      location: 'Indore, India',
      workMode: 'HYBRID',
      country: 'IN',
      salaryPeriod: 'YEAR',
      salaryMin: 1_800_000,
      salaryMax: 2_400_000,
    });
    // Blank is not an answer, and the API rejects an unknown field, so an
    // untouched optional one is absent rather than an empty string.
    expect(sent).not.toHaveProperty('experience');
    expect(sent).not.toHaveProperty('maxHikePercent');
    // No status: a new opening is a draft, and the API decides that.
    expect(sent).not.toHaveProperty('status');
    // AI phone screens on is the server's default.
    expect(sent).not.toHaveProperty('aiCallsEnabled');
  });

  it('sends AI phone screens switched off', async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();

    const toggle = screen.getByRole('switch', { name: 'AI phone screen' });
    expect(toggle).toBeChecked();
    await userEvent.setup().click(toggle);
    await fillAndSubmit();

    await waitFor(() => expect(createJob).toHaveBeenCalledTimes(1));
    expect(createJob.mock.calls[0][0]).toMatchObject({ aiCallsEnabled: false });
  });

  it('sends the experience range as the text the opening shows', async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/experience from/i), '2');
    await user.type(screen.getByLabelText(/experience to/i), '4');
    await fillAndSubmit();

    await waitFor(() => expect(createJob).toHaveBeenCalled());
    expect(createJob.mock.calls[0][0]).toMatchObject({ experience: '2-4 years' });
  });

  it('refuses an experience range that runs backwards', async () => {
    renderForm();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/experience from/i), '5');
    await user.type(screen.getByLabelText(/experience to/i), '2');
    await fillAndSubmit();

    expect(await screen.findByText('The maximum cannot be below the minimum.')).toBeVisible();
    expect(createJob).not.toHaveBeenCalled();
  });

  it("pays an opening abroad in its country's currency, typed whole", async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/salary from/i), '18');
    await user.click(screen.getByRole('combobox', { name: /country/i }));
    await user.click(screen.getByRole('option', { name: 'United Arab Emirates' }));
    // Not typed: it follows the country. And 18 lakhs is not 18 dirhams.
    expect(screen.getByLabelText(/currency/i)).toHaveAttribute('readonly');
    expect((screen.getByLabelText(/currency/i) as HTMLInputElement).value).toMatch(/^AED/);
    expect(screen.getByLabelText(/salary from/i)).toHaveValue('');

    await user.type(screen.getByLabelText(/job title/i), 'Chef');
    await user.type(screen.getByLabelText(/department/i), 'Kitchen');
    await pickWorkMode('On-site');
    await user.type(screen.getByLabelText(/city or town/i), 'Dubai');
    await user.type(screen.getByLabelText(/salary from/i), '96000');
    await user.type(screen.getByLabelText(/salary to/i), '120000');
    await user.type(screen.getByLabelText(/^job description$/i), 'Cooking.');
    await user.click(screen.getByRole('button', { name: /save as draft/i }));

    await waitFor(() => expect(createJob).toHaveBeenCalled());
    expect(createJob.mock.calls[0][0]).toMatchObject({
      location: 'Dubai, United Arab Emirates',
      country: 'AE',
      salaryPeriod: 'YEAR',
      salaryMin: 96_000,
      salaryMax: 120_000,
    });
  });

  it('needs no city when the role is remote', async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();
    const user = userEvent.setup();

    await pickWorkMode('Remote');
    expect(screen.getByLabelText(/city or town/i)).toBeDisabled();
    // Still asked: a remote role is paid in its country's currency.
    expect(screen.getByRole('combobox', { name: /country/i })).toBeEnabled();

    await user.type(screen.getByLabelText(/job title/i), 'Content Writer');
    await user.type(screen.getByLabelText(/department/i), 'Marketing');
    await user.type(screen.getByLabelText(/salary from/i), '6');
    await user.type(screen.getByLabelText(/salary to/i), '9');
    await user.type(screen.getByLabelText(/^job description$/i), 'Writing.');
    await user.click(screen.getByRole('button', { name: /save as draft/i }));

    await waitFor(() => expect(createJob).toHaveBeenCalled());
    expect(createJob.mock.calls[0][0]).toMatchObject({ location: 'Remote', workMode: 'REMOTE' });
  });

  it('asks how the work is done rather than assuming it', async () => {
    // Maya tells candidates this, so it is never a default.
    renderForm();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/job title/i), 'Content Writer');
    await user.type(screen.getByLabelText(/department/i), 'Marketing');
    await user.type(screen.getByLabelText(/city or town/i), 'Indore');
    await user.type(screen.getByLabelText(/salary from/i), '6');
    await user.type(screen.getByLabelText(/salary to/i), '9');
    await user.type(screen.getByLabelText(/^job description$/i), 'Writing.');
    await user.click(screen.getByRole('button', { name: /save as draft/i }));

    expect(await screen.findByText('Pick how the work is done.')).toBeVisible();
    expect(createJob).not.toHaveBeenCalled();
  });

  it('leaves the hike empty unless the HR fills it in (2026-10-03)', async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();

    const hike = screen.getByLabelText(/max hike on current salary/i);
    expect(hike).toHaveValue('');
    await userEvent.type(hike, '25');
    await fillAndSubmit();

    await waitFor(() => expect(createJob).toHaveBeenCalled());
    expect(createJob.mock.calls[0][0]).toMatchObject({ maxHikePercent: 25 });
  });

  it('asks how strict to be, and sends the bar it was left at or moved to', async () => {
    // T39.3: the question, its honesty note and the promise it can change.
    createJob.mockResolvedValue(SAVED);
    renderForm();

    expect(screen.getByText('How closely should candidates match?')).toBeVisible();
    expect(screen.getByText(/be honest here/i)).toBeVisible();
    expect(screen.getByText(/you can change this later/i)).toBeVisible();

    const slider = screen.getByRole('slider', { name: 'Minimum match' });
    expect(slider).toHaveValue('60');
    fireEvent.change(slider, { target: { value: '80' } });
    expect(screen.getByText('80%')).toBeVisible();

    await fillAndSubmit();

    await waitFor(() => expect(createJob).toHaveBeenCalled());
    expect(createJob.mock.calls[0][0]).toMatchObject({ minMatchPercent: 80 });
  });

  it('launches, then opens the new opening with its review', async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();

    await fillAndSubmit();

    // The celebration comes first and the opening replaces it. Navigating
    // immediately would play the launch over a screen already moving.
    expect(await screen.findByText(/your opening is live/i)).toBeVisible();
    expect(navigate).not.toHaveBeenCalled();

    // To the draft's own page, with the review popup open (T36): a draft takes
    // no CVs, so checking its summary and publishing is what comes next.
    await waitFor(
      () => expect(navigate).toHaveBeenCalledWith('/jobs/job-1', { state: { review: true } }),
      AFTER_LAUNCH,
    );
  });

  it('puts a refused field next to the field that was refused', async () => {
    createJob.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'VALIDATION_ERROR',
        message: 'Request validation failed',
        fieldErrors: [{ field: 'salaryMax', message: 'must be at least the minimum salary' }],
      }),
    );
    renderForm();

    await fillAndSubmit();

    const field = await screen.findByText('must be at least the minimum salary');
    // Inside the salary group, so it is read as part of the field rather than
    // as a stray sentence elsewhere on the page.
    expect(field.closest('[role="group"]')).toHaveAccessibleName(/salary/i);
    // And named in the summary, because on this form the field can be off
    // screen by the time the message appears.
    expect(screen.getByText(/check salary to/i)).toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('explains a refusal that belongs to no field', async () => {
    createJob.mockRejectedValue(
      new ApiError({
        status: 403,
        code: 'EMAIL_NOT_VERIFIED',
        message: 'Confirm your email address before creating a job.',
      }),
    );
    renderForm();

    await fillAndSubmit();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Confirm your email address before creating a job.',
    );
  });

  it('says how many free openings are left before the form is filled in', async () => {
    fetchFreePlan.mockResolvedValue(freePlan(3));
    renderPage();

    expect(await screen.findByText('2 of 5 free job openings left')).toBeInTheDocument();
  });

  it('says up front when every free opening is used, and where to get more', async () => {
    fetchFreePlan.mockResolvedValue(freePlan(5));
    renderPage();

    expect(
      await screen.findByText(/created all 5 job openings the free plan includes/),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /paid plan/i })).toHaveAttribute(
      'href',
      '/contact?topic=BILLING',
    );
  });

  it('points to a paid plan when saving is refused over the free openings', async () => {
    createJob.mockRejectedValue(
      new ApiError({
        status: 403,
        code: 'FREE_JOB_LIMIT_REACHED',
        message: "You've created all 5 openings the free plan includes.",
      }),
    );
    renderForm();

    await fillAndSubmit();

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent("You've created all 5 openings the free plan includes.");
    expect(within(alert).getByRole('link', { name: /paid plan/i })).toHaveAttribute(
      'href',
      '/contact?topic=BILLING',
    );
  });

  it('uploads the chosen file against the job it just created', async () => {
    createJob.mockResolvedValue(SAVED);
    uploadJd.mockResolvedValue({ ...SAVED, jdFileName: 'jd.pdf' });
    renderForm();

    await fillAndSubmit({ file: A_PDF() });

    await waitFor(() => expect(uploadJd).toHaveBeenCalled());
    expect(uploadJd.mock.calls[0][0]).toBe('job-1');
    expect((uploadJd.mock.calls[0][1] as File).name).toBe('jd.pdf');
    await waitFor(
      () => expect(navigate).toHaveBeenCalledWith('/jobs/job-1', { state: { review: true } }),
      AFTER_LAUNCH,
    );
  });

  it('keeps the saved opening when the file is refused, and says so', async () => {
    // The opening exists, losing everything typed because the attachment was
    // wrong would be the worst possible answer here.
    createJob.mockResolvedValue(SAVED);
    uploadJd.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'UNSUPPORTED_FILE_TYPE',
        message: 'A job description must be a PDF or a Word (.docx) document.',
        fieldErrors: [{ field: 'file', message: 'must be a PDF or a .docx document' }],
      }),
    );
    renderForm();

    await fillAndSubmit({ file: new File(['<html>'], 'jd.pdf', { type: 'application/pdf' }) });

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('The opening was saved, but the file was not attached.');
    expect(alert).toHaveTextContent('must be a PDF or a .docx document');
    // Still on the form: navigating away would hide the fact that the file did
    // not make it.
    expect(navigate).not.toHaveBeenCalled();
  });

  it('says what to do about a file that is too large', async () => {
    createJob.mockResolvedValue(SAVED);
    uploadJd.mockRejectedValue(
      new ApiError({
        status: 413,
        code: 'REQUEST_TOO_LARGE',
        message: 'The request is larger than the 10485760 byte limit.',
      }),
    );
    renderForm();

    await fillAndSubmit({ file: A_PDF() });

    // Not the server's sentence, which counts bytes at somebody who is
    // choosing a file.
    expect(await screen.findByRole('alert')).toHaveTextContent(/too large.*under 5 MB/i);
  });

  it('takes the description as a file instead of as text', async () => {
    // The form said "or" and then required both: the upload was optional and
    // the textarea was refused when empty, so the only way through was to fill
    // in both. Either half is a complete answer now.
    createJob.mockResolvedValue(SAVED);
    uploadJd.mockResolvedValue({ ...SAVED, jdFileName: 'jd.pdf' });
    renderForm();

    await fillAndSubmit({ file: A_PDF() });

    await waitFor(() => expect(createJob).toHaveBeenCalled());
    expect(createJob.mock.calls[0][0].description).toBe('');
  });

  it('will not save an opening with no description at all', async () => {
    // Either one, but not neither, the requirements are read out of it, so an
    // opening without one screens nobody against anything.
    renderForm();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/job title/i), 'Senior Backend Engineer');
    await user.type(screen.getByLabelText(/department/i), 'Engineering');
    await user.type(screen.getByLabelText(/city or town/i), 'Indore');
    await user.type(screen.getByLabelText(/city or town/i), 'Indore');
    await user.type(screen.getByLabelText(/salary from/i), '18');
    await user.type(screen.getByLabelText(/salary to/i), '24');

    await user.click(screen.getByRole('button', { name: /save as draft/i }));

    expect(
      await screen.findByText(/paste the job description, or attach the document/i),
    ).toBeInTheDocument();
    expect(createJob).not.toHaveBeenCalled();
  });

  it('disables the text once a document is attached, and the other way round', async () => {
    renderForm();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/^job description$/i), 'Python and PostgreSQL.');
    expect(screen.getByLabelText(/job description document/i)).toBeDisabled();

    await user.clear(screen.getByLabelText(/^job description$/i));
    await user.upload(screen.getByLabelText(/job description document/i), A_PDF());

    expect(screen.getByLabelText(/^job description$/i)).toBeDisabled();
  });

  it("sends a cook's band by the month, in rupees (2026-10-05)", async () => {
    createJob.mockResolvedValue(SAVED);
    renderForm();
    const user = userEvent.setup();
    await user.click(screen.getByRole('combobox', { name: /salary paid/i }));
    await user.click(screen.getByRole('option', { name: /a month/i }));

    await fillAndSubmit({ salaryFrom: '25000', salaryTo: '32000' });

    await waitFor(() => expect(createJob).toHaveBeenCalled());
    expect(createJob.mock.calls[0][0]).toMatchObject({
      salaryPeriod: 'MONTH',
      salaryMin: 25_000,
      salaryMax: 32_000,
    });
  });

  it('empties the band when the period changes, since 25000 a month is not 25000 lakhs', async () => {
    renderForm();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/salary from/i), '18');

    await user.click(screen.getByRole('combobox', { name: /salary paid/i }));
    await user.click(screen.getByRole('option', { name: /a month/i }));

    expect(screen.getByLabelText(/salary from/i)).toHaveValue('');
  });

  it('will not let a salary be negative, or letters', async () => {
    // `type="number"` accepted `-5` and `1e9` and sent both: the HTML spec's
    // "number" is a floating-point literal. These fields take digits and one
    // point, so there is nothing to reject on submit.
    renderForm();
    const user = userEvent.setup();
    const from = screen.getByLabelText(/salary from/i);

    await user.type(from, '-18');
    expect(from).toHaveValue('18');

    await user.clear(from);
    await user.type(from, '1e9');
    expect(from).toHaveValue('19');
  });

  it('refuses a band that runs backwards before asking the server', async () => {
    renderForm();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/job title/i), 'Senior Backend Engineer');
    await user.type(screen.getByLabelText(/department/i), 'Engineering');
    await user.type(screen.getByLabelText(/city or town/i), 'Indore');
    await user.type(screen.getByLabelText(/city or town/i), 'Indore');
    await user.type(screen.getByLabelText(/salary from/i), '24');
    await user.type(screen.getByLabelText(/salary to/i), '18');
    await user.type(screen.getByLabelText(/^job description$/i), 'Python and PostgreSQL.');

    await user.click(screen.getByRole('button', { name: /save as draft/i }));

    expect(
      await screen.findByText(/the top of the band cannot be below the bottom/i),
    ).toBeInTheDocument();
    expect(createJob).not.toHaveBeenCalled();
  });

  it('does not create the job twice while the first request is in flight', async () => {
    createJob.mockImplementation(() => new Promise(() => {}));
    renderForm();

    await fillAndSubmit();

    const button = screen.getByRole('button', { name: /saving/i });
    expect(button).toBeDisabled();
    expect(createJob).toHaveBeenCalledTimes(1);
  });
});
