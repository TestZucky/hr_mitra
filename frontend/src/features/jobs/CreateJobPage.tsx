import { Upload } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card, CardHeader } from '@/components/ui/Card';
import { FormField, Input, Select, Textarea } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import type { Job } from '@/types';
import { createJob, uploadJd, type NewJob } from './api';
import { JOB_LOCATIONS, NOTICE_PERIODS } from './constants';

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

export function CreateJobPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState<JobForm>(INITIAL_FORM);
  const [jdFile, setJdFile] = useState<File | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);

  const setField = (key: keyof JobForm, value: string) =>
    setForm((previous) => ({ ...previous, [key]: value }));

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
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

    // The list fetches on mount, so the new draft is there without a reload.
    navigate(paths.jobs);
  };

  return (
    <div className="max-w-[720px] p-4 sm:p-6 lg:p-8">
      <PageHeader
        title="Create Opening"
        subtitle="Fill in the details to create a new job opening."
        backTo={paths.jobs}
        className="mb-7"
      />

      <form onSubmit={handleSubmit}>
        <Card>
          <CardHeader className="px-4 py-5 sm:px-6">Job details</CardHeader>
          <div className="grid grid-cols-1 gap-4 px-4 py-5 sm:grid-cols-2 sm:px-6">
            <FormField label="Job title *" className="col-span-full" error={fieldErrors.title}>
              <Input
                value={form.title}
                onChange={(event) => setField('title', event.target.value)}
                placeholder="e.g. Senior Backend Engineer"
                required
              />
            </FormField>
            <FormField label="Department *" error={fieldErrors.department}>
              <Input
                value={form.department}
                onChange={(event) => setField('department', event.target.value)}
                placeholder="e.g. Engineering"
                required
              />
            </FormField>
            <FormField label="Location *" error={fieldErrors.location}>
              <Select
                value={form.location}
                onChange={(event) => setField('location', event.target.value)}
              >
                {JOB_LOCATIONS.map((location) => (
                  <option key={location}>{location}</option>
                ))}
              </Select>
            </FormField>
            <FormField label="Salary min (LPA) *" error={fieldErrors.salaryMinLpa}>
              <Input
                type="number"
                min={0}
                value={form.salaryMin}
                onChange={(event) => setField('salaryMin', event.target.value)}
                placeholder="e.g. 18"
                required
              />
            </FormField>
            <FormField label="Salary max (LPA) *" error={fieldErrors.salaryMaxLpa}>
              <Input
                type="number"
                min={0}
                value={form.salaryMax}
                onChange={(event) => setField('salaryMax', event.target.value)}
                placeholder="e.g. 24"
                required
              />
            </FormField>
            <FormField label="Experience required" error={fieldErrors.experience}>
              <Input
                value={form.experience}
                onChange={(event) => setField('experience', event.target.value)}
                placeholder="e.g. 4–7 years"
              />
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

        <Card className="mt-4">
          <CardHeader className="px-4 py-5 sm:px-6">Job description</CardHeader>
          <div className="px-4 py-5 sm:px-6">
            <label className="mb-4 block cursor-pointer rounded-control border border-dashed border-line-strong bg-canvas px-5 py-6 text-center">
              <input
                type="file"
                accept=".pdf,.docx"
                className="sr-only"
                // The file itself, not its name: the name is for showing, and
                // the server decides what the file is by reading it.
                onChange={(event) => setJdFile(event.target.files?.[0] ?? null)}
              />
              <Upload size={20} strokeWidth={1.5} className="mx-auto mb-2 text-ink-subtle" />
              <div className="text-[13px] font-medium text-ink-muted">
                {jdFile?.name ?? 'Upload JD document'}
              </div>
              <div className="mt-1 text-[12px] text-ink-subtle">PDF or DOCX, up to 5 MB</div>
            </label>
            <div className="mb-3 text-center text-[12px] text-ink-subtle">or paste below</div>
            <Textarea
              aria-label="Job description"
              value={form.jd}
              onChange={(event) => setField('jd', event.target.value)}
              placeholder="Paste the full job description here…"
              className="h-40"
            />
            {fieldErrors.description && (
              <p role="alert" className="mt-1 text-[12px] text-reject">
                {fieldErrors.description}
              </p>
            )}
          </div>
        </Card>

        {formError && (
          <p
            role="alert"
            className="mt-4 rounded-md border border-reject-line bg-reject-tint px-3 py-2.5 text-[13px] text-reject"
          >
            {formError}
          </p>
        )}

        <div className="mt-5 flex justify-end gap-2.5 max-sm:flex-col-reverse">
          <Link
            to={paths.jobs}
            className={buttonStyles({ variant: 'ghost', className: 'max-sm:justify-center' })}
          >
            Cancel
          </Link>
          <Button type="submit" className="max-sm:justify-center" disabled={isSaving}>
            {isSaving ? 'Saving…' : 'Save as Draft'}
          </Button>
        </div>
      </form>
    </div>
  );
}
