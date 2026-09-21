import { Upload } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card, CardHeader } from '@/components/ui/Card';
import { FormField, Input, Select, Textarea } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { paths } from '@/routes/paths';
import type { Job } from '@/types';
import { JOB_LOCATIONS, NOTICE_PERIODS } from './constants';
import { useJobs } from './useJobs';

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

/** Shaped like what `POST /jobs` answers with, which is what T09a.4 replaces
 * this with. A new opening is always a draft — the API decides that, and so
 * does the one button on this form. */
function toDraftJob(form: JobForm, jdFileName: string | null): Job {
  return {
    id: `j${Date.now()}`,
    title: form.title,
    description: form.jd,
    department: form.department,
    location: form.location,
    // Two decimals, as `numeric(5, 2)` sends them back.
    salaryMinLpa: toLpa(form.salaryMin),
    salaryMaxLpa: toLpa(form.salaryMax),
    experience: form.experience,
    noticePeriod: form.noticePeriod,
    jdFileName,
    status: 'DRAFT',
    requirementsStatus: 'PENDING',
  };
}

function toLpa(amount: string): string | null {
  const parsed = Number(amount);
  return amount.trim() !== '' && Number.isFinite(parsed) ? parsed.toFixed(2) : null;
}

export function CreateJobPage() {
  const { addJob } = useJobs();
  const navigate = useNavigate();
  const [form, setForm] = useState<JobForm>(INITIAL_FORM);
  const [jdFileName, setJdFileName] = useState<string | null>(null);

  const setField = (key: keyof JobForm, value: string) =>
    setForm((previous) => ({ ...previous, [key]: value }));

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    addJob(toDraftJob(form, jdFileName));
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
            <FormField label="Job title *" className="col-span-full">
              <Input
                value={form.title}
                onChange={(event) => setField('title', event.target.value)}
                placeholder="e.g. Senior Backend Engineer"
                required
              />
            </FormField>
            <FormField label="Department *">
              <Input
                value={form.department}
                onChange={(event) => setField('department', event.target.value)}
                placeholder="e.g. Engineering"
                required
              />
            </FormField>
            <FormField label="Location *">
              <Select
                value={form.location}
                onChange={(event) => setField('location', event.target.value)}
              >
                {JOB_LOCATIONS.map((location) => (
                  <option key={location}>{location}</option>
                ))}
              </Select>
            </FormField>
            <FormField label="Salary min (LPA) *">
              <Input
                type="number"
                min={0}
                value={form.salaryMin}
                onChange={(event) => setField('salaryMin', event.target.value)}
                placeholder="e.g. 18"
                required
              />
            </FormField>
            <FormField label="Salary max (LPA) *">
              <Input
                type="number"
                min={0}
                value={form.salaryMax}
                onChange={(event) => setField('salaryMax', event.target.value)}
                placeholder="e.g. 24"
                required
              />
            </FormField>
            <FormField label="Experience required">
              <Input
                value={form.experience}
                onChange={(event) => setField('experience', event.target.value)}
                placeholder="e.g. 4–7 years"
              />
            </FormField>
            <FormField label="Notice period accepted">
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
                onChange={(event) => setJdFileName(event.target.files?.[0]?.name ?? null)}
              />
              <Upload size={20} strokeWidth={1.5} className="mx-auto mb-2 text-ink-subtle" />
              <div className="text-[13px] font-medium text-ink-muted">
                {jdFileName ?? 'Upload JD document'}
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
          </div>
        </Card>

        <div className="mt-5 flex justify-end gap-2.5 max-sm:flex-col-reverse">
          <Link
            to={paths.jobs}
            className={buttonStyles({ variant: 'ghost', className: 'max-sm:justify-center' })}
          >
            Cancel
          </Link>
          <Button type="submit" className="max-sm:justify-center">
            Save as Draft
          </Button>
        </div>
      </form>
    </div>
  );
}
