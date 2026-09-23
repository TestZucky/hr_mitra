import { useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card, CardHeader } from '@/components/ui/Card';
import { ComboBox, FormField, NumberField, Select } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import type { Job } from '@/types';
import { createJob, uploadJd, type NewJob } from './api';
import { JdInput } from './components/JdInput';
import {
  COMMON_DEPARTMENTS,
  COMMON_JOB_TITLES,
  EXPERIENCE_BANDS,
  JOB_LOCATIONS,
  MAX_SALARY_LPA,
  NOTICE_PERIODS,
  SALARY_DECIMALS,
} from './constants';
import { useJobCount } from './useJobCount';

interface JobForm {
  title: string;
  department: string;
  location: string;
  salaryMin: string;
  salaryMax: string;
  experience: string;
  noticePeriod: string;
  jd: string;
}

const INITIAL_FORM: JobForm = {
  title: '',
  department: '',
  location: 'Pune',
  salaryMin: '',
  salaryMax: '',
  experience: '',
  noticePeriod: '30 days',
  jd: '',
};

/** The request body. Optional fields are left out rather than sent empty: the
 * API treats a blank string as something somebody meant. No `status` — a new
 * opening is always a draft, which the API decides and the one button says. */
function toNewJob(form: JobForm): NewJob {
  return {
    title: form.title.trim(),
    // May be empty, and legitimately is when the JD was attached as a file
    // instead — `PUT /jobs/{id}/jd` reads the document's text into it.
    description: form.jd.trim(),
    department: form.department.trim(),
    location: form.location,
    salaryMinLpa: form.salaryMin,
    salaryMaxLpa: form.salaryMax,
    ...(form.experience.trim() ? { experience: form.experience.trim() } : {}),
    ...(form.noticePeriod ? { noticePeriod: form.noticePeriod } : {}),
  };
}

/** The form's own name for a field, given the API's. They match today; this is
 * the one place to fix it when they stop. */
const FIELD_LABELS: Record<string, string> = {
  title: 'Job title',
  description: 'Job description',
  department: 'Department',
  location: 'Location',
  salaryMinLpa: 'Salary min',
  salaryMaxLpa: 'Salary max',
};

/**
 * What to say when the JD file is refused.
 *
 * The server decides this by reading the file, so a `.pdf` that is not one is
 * refused here and the message has to explain that rather than repeat the name.
 */
function fileMessage(error: ApiError): string {
  if (error.status === 413) return 'That file is too large. Try one under 10 MB.';
  return error.fieldError('file') ?? error.message;
}

/**
 * What this form can answer before asking the server.
 *
 * Only the things the server would refuse and the form already knows: a
 * description that is neither typed nor attached, and a pay band that runs
 * backwards. Everything else is the API's to judge — duplicating its rules here
 * is how the two drift apart.
 */
function localProblems(form: JobForm, jdFile: File | null): Record<string, string> {
  const problems: Record<string, string> = {};

  if (form.jd.trim() === '' && jdFile === null) {
    problems.description = 'Paste the job description, or attach the document.';
  }

  const min = Number(form.salaryMin);
  const max = Number(form.salaryMax);
  if (form.salaryMin !== '' && form.salaryMax !== '' && max < min) {
    problems.salaryMaxLpa = 'The top of the band cannot be below the bottom.';
  }

  return problems;
}

export function CreateJobPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { report } = useJobCount();
  // Handed over by `FirstRun`, which takes the job description on the screen a
  // new account lands on — so the field it already answered arrives filled in
  // rather than being asked for twice. Read once, into the initial state: a
  // later re-render must not overwrite what is being typed.
  const [form, setForm] = useState<JobForm>(() => {
    const handedOver = (location.state as { description?: string } | null)?.description;
    return handedOver ? { ...INITIAL_FORM, jd: handedOver } : INITIAL_FORM;
  });
  const [jdFile, setJdFile] = useState<File | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);

  const setField = (key: keyof JobForm, value: string) =>
    setForm((previous) => ({ ...previous, [key]: value }));

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();

    const problems = localProblems(form, jdFile);
    if (Object.keys(problems).length > 0) {
      setFieldErrors(problems);
      setFormError(
        `Check ${Object.keys(problems)
          .map((key) => FIELD_LABELS[key])
          .join(', ')}.`,
      );
      return;
    }

    setIsSaving(true);
    setFieldErrors({});
    setFormError(null);

    let job: Job;
    try {
      job = await createJob(toNewJob(form));
    } catch (cause) {
      setIsSaving(false);
      if (cause instanceof ApiError && cause.fieldErrors.length > 0) {
        setFieldErrors(
          Object.fromEntries(cause.fieldErrors.map(({ field, message }) => [field, message])),
        );
        // Named as well as highlighted: on a long form the field that was
        // refused can be off screen when the message appears.
        setFormError(
          `Check ${cause.fieldErrors.map(({ field }) => FIELD_LABELS[field] ?? field).join(', ')}.`,
        );
        return;
      }
      setFormError(cause instanceof ApiError ? cause.message : 'Something went wrong.');
      return;
    }

    // The job exists either way. A refused file is the *upload* failing, not
    // the opening — so the draft is kept and the person is told about the file,
    // rather than losing everything they typed over a wrong attachment.
    if (jdFile) {
      try {
        await uploadJd(job.id, jdFile);
      } catch (cause) {
        setIsSaving(false);
        setFormError(
          cause instanceof ApiError
            ? `The opening was saved, but the file was not attached. ${fileMessage(cause)}`
            : 'The opening was saved, but the file could not be attached.',
        );
        return;
      }
    }

    // The shell's Candidates link turns on the moment there is an opening, and
    // it has no other way to find out without asking.
    report(true);
    // The list fetches on mount, so the new draft is there without a reload —
    // and it is the list that plays the launch, because that is the screen the
    // opening actually appears on.
    navigate(paths.jobs, { state: { launched: job.title } });
  };

  return (
    <div className="mx-auto max-w-[760px] p-4 sm:p-6 lg:p-10">
      <PageHeader
        title="Create an opening"
        subtitle="Two minutes now, and every CV that arrives is screened against it."
        backTo={paths.jobs}
        className="mb-7"
      />

      <form onSubmit={handleSubmit} noValidate>
        <Card>
          <CardHeader>The role</CardHeader>
          <div className="grid grid-cols-1 gap-5 px-5 py-6 sm:grid-cols-2 sm:px-7">
            <FormField
              label="Job title"
              className="col-span-full"
              error={fieldErrors.title}
              hint="Pick one of the usual titles, or type your own."
              required
            >
              <ComboBox
                suggestions={COMMON_JOB_TITLES}
                value={form.title}
                onChange={(event) => setField('title', event.target.value)}
                placeholder="e.g. Senior Backend Engineer"
                aria-invalid={fieldErrors.title ? true : undefined}
                required
              />
            </FormField>
            <FormField label="Department" error={fieldErrors.department} required>
              <ComboBox
                suggestions={COMMON_DEPARTMENTS}
                value={form.department}
                onChange={(event) => setField('department', event.target.value)}
                placeholder="e.g. Engineering"
                aria-invalid={fieldErrors.department ? true : undefined}
                required
              />
            </FormField>
            <FormField label="Location" error={fieldErrors.location} required>
              <Select
                value={form.location}
                onChange={(event) => setField('location', event.target.value)}
              >
                {JOB_LOCATIONS.map((location) => (
                  <option key={location}>{location}</option>
                ))}
              </Select>
            </FormField>
            {/* `NumberField`, not `type="number"`: that accepts `e`, `+`, `-`
                and a second point, so the old form took `-5` and `1e9` and
                sent both. There is no negative to reject here because there is
                no way to type one. */}
            <FormField label="Salary from (LPA)" error={fieldErrors.salaryMinLpa} required>
              <NumberField
                value={form.salaryMin}
                onValueChange={(value) => setField('salaryMin', value)}
                max={MAX_SALARY_LPA}
                decimals={SALARY_DECIMALS}
                placeholder="18"
                aria-invalid={fieldErrors.salaryMinLpa ? true : undefined}
                required
              />
            </FormField>
            <FormField label="Salary to (LPA)" error={fieldErrors.salaryMaxLpa} required>
              <NumberField
                value={form.salaryMax}
                onValueChange={(value) => setField('salaryMax', value)}
                max={MAX_SALARY_LPA}
                decimals={SALARY_DECIMALS}
                placeholder="24"
                aria-invalid={fieldErrors.salaryMaxLpa ? true : undefined}
                required
              />
            </FormField>
            {/* A band rather than free text. The column is still a string —
                "3-5 years" is what T13 reads — but a text field here took
                "-5 years" and "abcd" and sent both. */}
            <FormField label="Experience" error={fieldErrors.experience}>
              <Select
                value={form.experience}
                onChange={(event) => setField('experience', event.target.value)}
              >
                {EXPERIENCE_BANDS.map((band) => (
                  <option key={band || 'any'} value={band}>
                    {band || 'Any experience'}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label="Notice period accepted" error={fieldErrors.noticePeriod}>
              <Select
                value={form.noticePeriod}
                onChange={(event) => setField('noticePeriod', event.target.value)}
              >
                {NOTICE_PERIODS.map((period) => (
                  <option key={period}>{period}</option>
                ))}
              </Select>
            </FormField>
          </div>
        </Card>

        <Card className="mt-5">
          <CardHeader>
            Job description
            <p className="mt-1 text-[13px] font-normal text-ink-muted">
              Attach the document or paste the text — either one. This is what the requirements are
              read out of.
            </p>
          </CardHeader>
          <div className="px-5 py-6 sm:px-7">
            <JdInput
              file={jdFile}
              onFileChange={setJdFile}
              text={form.jd}
              onTextChange={(value) => setField('jd', value)}
              error={fieldErrors.description}
            />
          </div>
        </Card>

        {formError && (
          <p
            role="alert"
            className="mt-5 rounded-control border border-reject-line bg-reject-tint px-3.5 py-3 text-[13px] text-reject"
          >
            {formError}
          </p>
        )}

        <div className="mt-6 flex justify-end gap-2.5 max-sm:flex-col-reverse">
          <Link to={paths.jobs} className={buttonStyles({ variant: 'ghost' })}>
            Cancel
          </Link>
          <Button type="submit" disabled={isSaving}>
            {isSaving ? 'Saving…' : 'Save as draft'}
          </Button>
        </div>
      </form>
    </div>
  );
}
