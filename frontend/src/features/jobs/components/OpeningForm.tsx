import { useId, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card, CardHeader } from '@/components/ui/Card';
import { ComboBox, Dropdown, FormField, Input, NumberField } from '@/components/ui/FormControls';
import { Switch } from '@/components/ui/Switch';
import { PaidPlanLink } from '@/features/plan/PaidPlanLink';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import type { Job, SalaryPeriod, WorkMode } from '@/types';
import { createJob, reviewJob, uploadJd, type NewJob, type OpeningDetails } from '../api';
import {
  COMMON_DEPARTMENTS,
  COMMON_JOB_TITLES,
  experienceText,
  MAX_HIKE_PERCENT,
  MAX_REQUIREMENT_YEARS,
  MAX_SALARY_A_MONTH,
  MAX_SALARY_A_YEAR,
  MAX_SALARY_LPA,
  NOTICE_PERIODS,
  SALARY_DECIMALS,
  salaryPeriodLabels,
  WORK_MODE_LABELS,
} from '../constants';
import {
  COUNTRIES,
  countryCoded,
  countryNamed,
  DEFAULT_COUNTRY,
  locationText,
  PLACE_ALIASES,
  PLACES_BY_COUNTRY,
} from '../locations';
import { JdInput } from './JdInput';
import { MatchBarField } from './MatchBarField';
import { RocketLaunch } from './RocketLaunch';

/**
 * Everything an opening needs, and the one request that creates it.
 *
 * **One form, two places.** It is the whole of `CreateJobPage`, and it is also
 * what a new account sees on `/jobs` before it has anything, those were a form
 * and a screen that handed a half-answer to the form, which meant two ideas of
 * what an opening is and a job description carried through the navigation.
 * There is one now, and the first run creates the opening where it stands.
 *
 * `flat` is the only difference between the two: on its own page the sections
 * are cards on the canvas, and inside the first-run box they are plain, because
 * a card inside a card is a box inside a box.
 */

interface JobForm {
  title: string;
  department: string;
  /** Empty until picked: Maya tells candidates this, so it is never assumed. */
  workMode: WorkMode | '';
  country: string;
  /** The city or town in `country`. Unused for a remote role. */
  place: string;
  /** A month in rupees ("25000") or a year in lakhs ("18.5"), as typed. */
  salaryPeriod: SalaryPeriod;
  salaryMin: string;
  salaryMax: string;
  experienceMin: string;
  experienceMax: string;
  noticePeriod: string;
  /** What the AI interviewer offers over current salary, in percent. Empty:
   * she only notes the expectation. */
  maxHike: string;
  jd: string;
  /** The strictness bar (T39.2). A number, not a string like the rest: it
   * comes from a slider, never from typing. */
  minMatchPercent: number;
  /** AI phone screens on by default (2026-10-02), with no limit. */
  aiCalls: boolean;
  /** Candidates must be allowed to work in the country, and whether a visa
   * is sponsored (2026-10-11). A work right, never a nationality. */
  needsWorkRights: boolean;
  sponsorsVisa: boolean;
}

const INITIAL_FORM: JobForm = {
  title: '',
  department: '',
  workMode: '',
  country: DEFAULT_COUNTRY,
  place: '',
  salaryPeriod: 'YEAR',
  salaryMin: '',
  salaryMax: '',
  experienceMin: '',
  experienceMax: '',
  noticePeriod: '30 days',
  // Optional (2026-10-03): the AI interviewer mentions it only when set.
  maxHike: '',
  jd: '',
  // The server's default too, so leaving the slider alone sends what it shows.
  minMatchPercent: 60,
  aiCalls: true,
  needsWorkRights: false,
  sponsorsVisa: false,
};

/** What the server calls a draft made from a JD until the JD names the role
 * (`DRAFT_TITLE` in `jobs/service.py`): not a title to put in the field. */
const DRAFT_TITLE = 'New opening';

/** The form filled in from an existing opening, reading back what the form
 * wrote: "Pune, India", "2-4 years", "18.00". Anything it cannot read back is
 * left empty, to type again, rather than guessed. */
function formFrom(job: Job): JobForm {
  const [place, country] = placeAndCountry(job);
  const { currency } = countryCoded(job.country);
  const [experienceMin, experienceMax] = yearsFrom(job.experience);
  const unnamed = job.reviewedAt === null && job.title === DRAFT_TITLE;
  return {
    ...INITIAL_FORM,
    title: unnamed ? '' : job.title,
    department: job.department ?? '',
    workMode: job.workMode ?? '',
    country,
    place,
    salaryPeriod: job.salaryPeriod ?? 'YEAR',
    salaryMin: typedAmount(job.salaryMin, job.salaryPeriod, currency),
    salaryMax: typedAmount(job.salaryMax, job.salaryPeriod, currency),
    experienceMin,
    experienceMax,
    noticePeriod: job.noticePeriod ?? '',
    maxHike: job.maxHikePercent === null ? '' : String(job.maxHikePercent),
    jd: job.description,
    minMatchPercent: job.minMatchPercent,
    aiCalls: job.aiCallsEnabled,
    needsWorkRights: job.needsWorkRights,
    sponsorsVisa: job.sponsorsVisa,
  };
}

/** The place and the country's name, from the location the form wrote
 * ("Dubai, United Arab Emirates") and the opening's country. */
function placeAndCountry(job: Job): [string, string] {
  const country = countryCoded(job.country).name;
  if (job.workMode === 'REMOTE' || !job.location) return ['', country];
  const suffix = `, ${country}`;
  return job.location.endsWith(suffix)
    ? [job.location.slice(0, -suffix.length), country]
    : [job.location, country];
}

const LAKH = 100_000;

/** Lakhs a year are the rupee's alone: every other currency is typed whole. */
function inLakhs(period: SalaryPeriod | null, currency: string): boolean {
  return period === 'YEAR' && currency === 'INR';
}

/** An amount as the form types it: a year in rupees in lakhs (1850000 is
 * "18.5"), anything else as it is. */
function typedAmount(units: number | null, period: SalaryPeriod | null, currency: string): string {
  if (units === null) return '';
  return inLakhs(period, currency) ? String(units / LAKH) : String(units);
}

/** What the form typed, as whole units: "18.5" lakhs a year is 1850000. */
function wholeUnits(typed: string, period: SalaryPeriod, currency: string): number {
  return inLakhs(period, currency) ? Math.round(Number(typed) * LAKH) : Number(typed);
}

/** `experienceText` read back: "Fresher", "3+ years", "Up to 3 years",
 * "2 years", "2-4 years". */
function yearsFrom(text: string | null): [string, string] {
  if (!text) return ['', ''];
  if (text === 'Fresher') return ['0', '0'];
  let match = /^(\d+)\+ years$/.exec(text);
  if (match) return [match[1], ''];
  match = /^Up to (\d+) years?$/.exec(text);
  if (match) return ['', match[1]];
  match = /^(\d+) years?$/.exec(text);
  if (match) return [match[1], match[1]];
  match = /^(\d+)-(\d+) years$/.exec(text);
  if (match) return [match[1], match[2]];
  return ['', ''];
}

const WORK_MODES = Object.keys(WORK_MODE_LABELS) as WorkMode[];
const WORK_MODE_BY_LABEL = Object.fromEntries(
  WORK_MODES.map((mode) => [WORK_MODE_LABELS[mode], mode]),
) as Record<string, WorkMode>;

/** The request body. Optional fields are left out rather than sent empty: the
 * API treats a blank string as something somebody meant. No `status`, a new
 * opening is always a draft, which the API decides and the one button says.
 * Only called once `localProblems` has found a work mode. */
function toNewJob(form: JobForm, workMode: WorkMode): NewJob {
  return {
    ...toDetails(form, workMode),
    // May be empty, and legitimately is when the JD was attached as a file
    // instead, `PUT /jobs/{id}/jd` reads the document's text into it.
    description: form.jd.trim(),
  };
}

/** The form without the description, which is all a draft's review sends. */
function toDetails(form: JobForm, workMode: WorkMode): OpeningDetails {
  const experience = experienceText(form.experienceMin, form.experienceMax);
  const { code, currency } = countryNamed(form.country);
  return {
    title: form.title.trim(),
    department: form.department.trim(),
    location: locationText(workMode === 'REMOTE', form.country, form.place),
    workMode,
    country: code,
    salaryPeriod: form.salaryPeriod,
    salaryMin: wholeUnits(form.salaryMin, form.salaryPeriod, currency),
    salaryMax: wholeUnits(form.salaryMax, form.salaryPeriod, currency),
    ...(experience ? { experience } : {}),
    ...(form.noticePeriod ? { noticePeriod: form.noticePeriod } : {}),
    ...(form.maxHike ? { maxHikePercent: Number(form.maxHike) } : {}),
    minMatchPercent: form.minMatchPercent,
    // On is the server's default, so only "off" is sent.
    ...(form.aiCalls ? {} : { aiCallsEnabled: false }),
    needsWorkRights: form.needsWorkRights,
    // Sponsoring means nothing for a role anybody may take.
    sponsorsVisa: form.needsWorkRights && form.sponsorsVisa,
  };
}

/** The form's own name for a field, given the API's. They match today; this is
 * the one place to fix it when they stop. */
const FIELD_LABELS: Record<string, string> = {
  title: 'Job title',
  description: 'Job description',
  department: 'Department',
  workMode: 'Work mode',
  location: 'City or town',
  salaryMin: 'Salary from',
  salaryMax: 'Salary to',
  salaryPeriod: 'Salary period',
  experience: 'Experience',
  maxHikePercent: 'Max hike',
};

/**
 * What to say when the JD file is refused.
 *
 * The server decides this by reading the file, so a `.pdf` that is not one is
 * refused here and the message has to explain that rather than repeat the name.
 */
function fileMessage(error: ApiError): string {
  if (error.status === 413) return 'That file is too large. Try one under 5 MB.';
  return error.fieldError('file') ?? error.message;
}

/**
 * What this form can answer before asking the server.
 *
 * Only what the form already knows: a description that is neither typed nor
 * attached, a place left empty, and a pay band or an experience range that runs
 * backwards. Everything else is the API's to judge, because duplicating its
 * rules here is how the two drift apart.
 */
function localProblems(
  form: JobForm,
  jdFile: File | null,
  documentOnly: boolean,
  hasJd: boolean,
): Record<string, string> {
  const problems: Record<string, string> = {};

  if (!hasJd && form.jd.trim() === '' && jdFile === null) {
    problems.description = documentOnly
      ? 'Attach the job description document.'
      : 'Paste the job description, or attach the document.';
  }

  if (form.workMode === '') {
    problems.workMode = 'Pick how the work is done.';
  }

  if (form.workMode !== 'REMOTE' && form.place.trim() === '') {
    problems.location = 'Pick or type the city or town.';
  }

  const min = Number(form.salaryMin);
  const max = Number(form.salaryMax);
  if (form.salaryMin !== '' && form.salaryMax !== '' && max < min) {
    problems.salaryMax = 'The top of the band cannot be below the bottom.';
  }

  if (
    form.experienceMin !== '' &&
    form.experienceMax !== '' &&
    Number(form.experienceMax) < Number(form.experienceMin)
  ) {
    problems.experience = 'The maximum cannot be below the minimum.';
  }

  return problems;
}

/** A titled block of fields: a card on its own page, a plain run of them
 * inside the first-run box. */
function Section({
  flat,
  title,
  note,
  className,
  children,
}: {
  flat: boolean;
  title: string;
  note?: string;
  className?: string;
  children: ReactNode;
}) {
  const noteLine = note && <p className="mt-1 text-[13px] font-normal text-ink-muted">{note}</p>;

  if (flat) {
    // The note beside the heading rather than inside it: a `<p>` nested in an
    // `<h2>` is invalid, and the browser closes the heading early for you.
    return (
      <section className={className}>
        <h2 className="text-[14px] leading-[22px] font-semibold tracking-[-0.1px] text-ink">
          {title}
        </h2>
        {noteLine}
        <div className="mt-4">{children}</div>
      </section>
    );
  }

  return (
    <Card className={className}>
      <CardHeader>
        {title}
        {noteLine}
      </CardHeader>
      <div className="px-5 py-6 sm:px-7">{children}</div>
    </Card>
  );
}

interface OpeningFormProps {
  /** Plain sections instead of cards, for the box on the first-run screen. */
  flat?: boolean;
  /** What the one button says. The opening is a draft either way. */
  submitLabel: string;
  /** Take the JD as a document and nothing else, no paste box, no "or". */
  documentOnly?: boolean;
  /** Where Cancel goes. Left out on the first run: there is nowhere back to. */
  cancelTo?: string;
  /** An opening to start from (2026-10-02, Duplicate): every field filled in
   * from it, to change what differs. The JD comes as its text. */
  copyOf?: Job;
  /** A draft made from a JD alone (JD-first, 2026-10-05): its form, filled
   * in from the JD, to check and save. It has its JD, so none is asked for. */
  draft?: Job;
}

export function OpeningForm({
  flat = false,
  submitLabel,
  cancelTo,
  documentOnly = false,
  copyOf,
  draft,
}: OpeningFormProps) {
  const navigate = useNavigate();
  const [form, setForm] = useState<JobForm>(() => {
    const from = draft ?? copyOf;
    return from ? formFrom(from) : INITIAL_FORM;
  });
  // What the JD filled in, said once above the form so the HR knows which
  // fields to check and which are theirs to fill.
  const [readFromJd] = useState(() => (draft ? filledIn(formFrom(draft)) : []));
  const [jdFile, setJdFile] = useState<File | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  // Refused for the free plan's openings, when the way on is a paid plan.
  const [atLimit, setAtLimit] = useState(false);
  // Set once the opening exists. From here the screen is a celebration of
  // something already true, and the only thing left is when the list appears.
  const [launched, setLaunched] = useState<Job | null>(null);

  const remote = form.workMode === 'REMOTE';
  const { currency } = countryNamed(form.country);

  const setField = (
    key: Exclude<keyof JobForm, 'minMatchPercent' | 'workMode' | 'salaryPeriod'>,
    value: string,
  ) => setForm((previous) => ({ ...previous, [key]: value }));

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();

    const problems = localProblems(form, jdFile, documentOnly, draft !== undefined);
    if (Object.keys(problems).length > 0 || form.workMode === '') {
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
    setAtLimit(false);

    let job: Job;
    try {
      job = draft
        ? await reviewJob(draft.id, toDetails(form, form.workMode))
        : await createJob(toNewJob(form, form.workMode));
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
      setAtLimit(cause instanceof ApiError && cause.code === 'FREE_JOB_LIMIT_REACHED');
      return;
    }

    // The job exists either way. A refused file is the *upload* failing, not
    // the opening, so the draft is kept and the person is told about the file,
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

    // The launch, then the opening itself with its review open (T36): a draft
    // takes no CVs, so the next thing to do is check its summary and publish.
    setLaunched(job);
  };

  return (
    <>
      {launched && (
        <RocketLaunch
          title={launched.title}
          onDone={() => navigate(paths.jobDetail(launched.id), { state: { review: true } })}
        />
      )}

      <form onSubmit={handleSubmit} noValidate>
        {draft && <ReadFromJd fields={readFromJd} />}
        {draft?.unofferedCountry && <CountryNotOfferedYet country={draft.unofferedCountry} />}
        <Section flat={flat} title="The role">
          <div
            className={cn(
              'grid grid-cols-1 gap-5 sm:grid-cols-2',
              // Three across only in the wide box: at 760px a third column
              // puts two combo boxes at 220px each.
              flat && 'lg:grid-cols-3',
            )}
          >
            <FormField
              label="Job title"
              className="col-span-full"
              error={fieldErrors.title}
              hint="Not in the list? Just type your own title, that's fine."
              required
            >
              <ComboBox
                suggestions={COMMON_JOB_TITLES}
                value={form.title}
                onValueChange={(value) => setField('title', value)}
                placeholder="e.g. Area Sales Manager"
                aria-invalid={fieldErrors.title ? true : undefined}
                required
              />
            </FormField>
            <FormField
              label="Department"
              error={fieldErrors.department}
              hint="Not in the list? Just type it, that's fine."
              required
            >
              <ComboBox
                suggestions={COMMON_DEPARTMENTS}
                value={form.department}
                onValueChange={(value) => setField('department', value)}
                placeholder="e.g. Sales"
                aria-invalid={fieldErrors.department ? true : undefined}
                required
              />
            </FormField>
            <FormField label="Work mode" error={fieldErrors.workMode} required>
              <Dropdown
                value={form.workMode ? WORK_MODE_LABELS[form.workMode] : ''}
                options={WORK_MODES.map((mode) => WORK_MODE_LABELS[mode])}
                onValueChange={(label) =>
                  setForm((previous) => ({ ...previous, workMode: WORK_MODE_BY_LABEL[label] }))
                }
                placeholder="On-site, hybrid or remote"
                aria-invalid={fieldErrors.workMode ? true : undefined}
              />
            </FormField>
            {/* Asked for a remote role too: the pay is in its currency. */}
            <FormField
              label="Country"
              hint={remote ? 'Where the role is paid from.' : undefined}
              required
            >
              <Dropdown
                value={form.country}
                options={COUNTRIES}
                // A place belongs to its country: a new country starts empty.
                // So do the amounts in a new currency: 18 lakhs is not 18
                // dirhams.
                onValueChange={(value) =>
                  setForm((previous) => ({
                    ...previous,
                    country: value,
                    place: '',
                    ...(currency === countryNamed(value).currency
                      ? {}
                      : { salaryMin: '', salaryMax: '' }),
                  }))
                }
              />
            </FormField>
            {/* Kept in place for a remote role, only disabled: removing it
                would shift every field after it into a different column. */}
            <FormField
              label="City or town"
              error={fieldErrors.location}
              hint={
                remote ? undefined : "Not in the list? Just type your city or town, that's fine."
              }
              required={!remote}
            >
              <ComboBox
                suggestions={PLACES_BY_COUNTRY[form.country] ?? []}
                aliases={PLACE_ALIASES}
                value={remote ? '' : form.place}
                onValueChange={(value) => setField('place', value)}
                placeholder={
                  remote
                    ? 'Anywhere'
                    : form.country === DEFAULT_COUNTRY
                      ? 'e.g. Indore'
                      : 'e.g. the city'
                }
                disabled={remote}
                aria-invalid={fieldErrors.location ? true : undefined}
                required={!remote}
              />
            </FormField>
            <FormField label="Currency" hint={`${currencyName(currency)}, set by the country.`}>
              <Input value={currency} readOnly disabled />
            </FormField>
            <SalaryField
              currency={currency}
              period={form.salaryPeriod}
              from={form.salaryMin}
              to={form.salaryMax}
              error={fieldErrors.salaryMin ?? fieldErrors.salaryMax ?? fieldErrors.salaryPeriod}
              onFrom={(value) => setField('salaryMin', value)}
              onTo={(value) => setField('salaryMax', value)}
              // The amounts meant something in the old period only: 25000
              // a month is not 25000 lakhs a year.
              onPeriod={(salaryPeriod) =>
                setForm((previous) => ({ ...previous, salaryPeriod, salaryMin: '', salaryMax: '' }))
              }
            />
            {/* Two numbers rather than fixed bands: "2-4 years" fits no band
                of "1-3" and "3-5". Sent as the text the opening shows. */}
            <FormField
              label="Experience from (years)"
              error={fieldErrors.experience}
              hint="Leave both empty for any experience. 0 to 0 is a fresher."
            >
              <NumberField
                value={form.experienceMin}
                onValueChange={(value) => setField('experienceMin', value)}
                max={MAX_REQUIREMENT_YEARS}
                placeholder="2"
                aria-invalid={fieldErrors.experience ? true : undefined}
              />
            </FormField>
            <FormField label="Experience to (years)">
              <NumberField
                value={form.experienceMax}
                onValueChange={(value) => setField('experienceMax', value)}
                max={MAX_REQUIREMENT_YEARS}
                placeholder="4"
                aria-invalid={fieldErrors.experience ? true : undefined}
              />
            </FormField>
            <FormField label="Notice period accepted" error={fieldErrors.noticePeriod}>
              <Dropdown
                value={form.noticePeriod}
                options={NOTICE_PERIODS}
                onValueChange={(value) => setField('noticePeriod', value)}
              />
            </FormField>
            {/* What the AI interviewer may say instead of the pay band, which
                never reaches her (2026-10-03): optional. */}
            <FormField
              label="Max hike on current salary (%)"
              error={fieldErrors.maxHikePercent}
              hint="Optional. If a candidate asks about the hike, the AI interviewer says up to this much. Leave empty and she says the hiring team will discuss pay."
            >
              <NumberField
                value={form.maxHike}
                onValueChange={(value) => setField('maxHike', value)}
                max={MAX_HIKE_PERCENT}
                placeholder="30"
                aria-invalid={fieldErrors.maxHikePercent ? true : undefined}
              />
            </FormField>
            {/* A plain on/off, asked once here and changeable on the job page
                (2026-10-02). */}
            <Switch
              className="col-span-full"
              label="AI phone screen"
              description="A short AI voice call for candidates who pass the CV screen."
              checked={form.aiCalls}
              onChange={(on) => setForm((previous) => ({ ...previous, aiCalls: on }))}
            />
            {/* A right to work there, never a nationality (2026-10-11):
                turning people down for where they are from is unlawful in
                most countries, asking if they may work there is not. */}
            <Switch
              className="col-span-full"
              label={`Candidates must be allowed to work in ${theCountry(form.country)}`}
              description="Citizens, residents or anyone with a valid work visa. A CV from another country is flagged, and the AI phone screen asks about it."
              checked={form.needsWorkRights}
              onChange={(on) => setForm((previous) => ({ ...previous, needsWorkRights: on }))}
            />
            {form.needsWorkRights && (
              <Switch
                className="col-span-full"
                label="We can sponsor a visa"
                description="A candidate who needs one is asked, and left for you to decide rather than marked as not eligible."
                checked={form.sponsorsVisa}
                onChange={(on) => setForm((previous) => ({ ...previous, sponsorsVisa: on }))}
              />
            )}
          </div>
        </Section>

        {!draft && (
          <Section
            flat={flat}
            className={flat ? 'mt-7' : 'mt-5'}
            title="Job description"
            // The quality of everything downstream, the requirements, every
            // CV's match and the interview's questions, rests on this, so the
            // form says so where the JD is given.
            note={
              documentOnly
                ? 'The document this role is written in. The more complete and detailed it is, the better your screening and interview results.'
                : 'Attach the document or paste the text, either one. The more complete and detailed your JD, the better your screening and interview results.'
            }
          >
            <JdInput
              file={jdFile}
              onFileChange={setJdFile}
              text={form.jd}
              onTextChange={(value) => setField('jd', value)}
              error={fieldErrors.description}
              documentOnly={documentOnly}
            />
          </Section>
        )}

        <Section
          flat={flat}
          className={flat ? 'mt-7' : 'mt-5'}
          title="How closely should candidates match?"
          note="At or above it a candidate passes; up to 5 points under, you decide; further under, they are rejected."
        >
          <MatchBarField
            value={form.minMatchPercent}
            onChange={(value) => setForm((previous) => ({ ...previous, minMatchPercent: value }))}
          />
        </Section>

        {formError && (
          <p
            role="alert"
            className="mt-5 rounded-control border border-reject-line bg-reject-tint px-3.5 py-3 text-[13px] text-reject"
          >
            {formError}
            {atLimit && (
              <>
                {' '}
                <PaidPlanLink />.
              </>
            )}
          </p>
        )}

        <div className="mt-6 flex justify-end gap-2.5 max-sm:flex-col-reverse">
          {cancelTo && (
            <Link to={cancelTo} className={buttonStyles({ variant: 'ghost' })}>
              Cancel
            </Link>
          )}
          <Button type="submit" disabled={isSaving}>
            {isSaving ? 'Saving…' : submitLabel}
          </Button>
        </div>
      </form>
    </>
  );
}

/** "United Arab Emirates Dirham" for AED, where the browser knows it: the
 * code alone fits the box at phone width, the name goes under it. */
/** A country's name as a sentence says it: "the United States", "India". */
function theCountry(name: string): string {
  return /^(United |Netherlands)/.test(name) ? `the ${name}` : name;
}

function currencyName(currency: string): string {
  try {
    return new Intl.DisplayNames(['en'], { type: 'currency' }).of(currency) ?? currency;
  } catch {
    return currency;
  }
}

interface SalaryFieldProps {
  /** The country's currency: rupees are typed in lakhs a year, the rest whole. */
  currency: string;
  period: SalaryPeriod;
  from: string;
  to: string;
  error?: string;
  onFrom: (value: string) => void;
  onTo: (value: string) => void;
  onPeriod: (period: SalaryPeriod) => void;
}

/**
 * The pay band in one row, "[25000] to [32000] [₹ a month]" (2026-10-05): a
 * cook is hired by the month in rupees and a developer by the year in lakhs,
 * and each HR types the band the way their job post says it.
 *
 * A group rather than a `FormField`: that is one `<label>` for one control,
 * and this is three, each named on its own.
 *
 * `NumberField`, not `type="number"`: that accepts `e`, `+`, `-` and a second
 * point, so the old form took `-5` and `1e9` and sent both. There is no
 * negative to reject here because there is no way to type one.
 */
function SalaryField({
  currency,
  period,
  from,
  to,
  error,
  onFrom,
  onTo,
  onPeriod,
}: SalaryFieldProps) {
  const captionId = useId();
  const monthly = period === 'MONTH';
  const lakhs = inLakhs(period, currency);
  const labels = salaryPeriodLabels(currency);
  const periodByLabel = Object.fromEntries(
    Object.entries(labels).map(([key, label]) => [label, key as SalaryPeriod]),
  );
  const amount = {
    max: monthly ? MAX_SALARY_A_MONTH : lakhs ? MAX_SALARY_LPA : MAX_SALARY_A_YEAR,
    decimals: lakhs ? SALARY_DECIMALS : 0,
    'aria-invalid': error ? true : undefined,
    required: true,
  };
  return (
    <div role="group" aria-labelledby={captionId} className="sm:col-span-2">
      <span
        id={captionId}
        className="mb-1.5 flex items-center gap-1 text-[13px] font-medium text-ink"
      >
        Salary
        <span aria-hidden className="text-reject">
          *
        </span>
        <span className="sr-only">(required)</span>
      </span>
      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 sm:grid-cols-[1fr_auto_1fr_10rem]">
        <NumberField
          aria-label="Salary from"
          value={from}
          onValueChange={onFrom}
          placeholder={monthly ? '25000' : lakhs ? '18' : '90000'}
          {...amount}
        />
        <span className="text-[13px] text-ink-muted">to</span>
        <NumberField
          aria-label="Salary to"
          value={to}
          onValueChange={onTo}
          placeholder={monthly ? '32000' : lakhs ? '24' : '120000'}
          {...amount}
        />
        <div className="col-span-full sm:col-span-1">
          <Dropdown
            aria-label="Salary paid"
            value={labels[period]}
            options={Object.values(labels)}
            onValueChange={(label) => onPeriod(periodByLabel[label])}
          />
        </div>
      </div>
      {error ? (
        <span role="alert" className="mt-1.5 block text-[12px] text-reject">
          {error}
        </span>
      ) : (
        <span className="mt-1.5 block text-[12px] text-ink-muted">
          {currency !== 'INR'
            ? `In ${currency} ${monthly ? 'a month, e.g. 8000' : 'a year, e.g. 90000'}.`
            : monthly
              ? 'In rupees a month, e.g. 25000.'
              : 'In lakhs a year, e.g. 18.5 for ₹18.5 lakh.'}
        </span>
      )}
    </div>
  );
}

/** The form's fields a JD filled in, in the order the form asks them. */
function filledIn(form: JobForm): string[] {
  return [
    form.title && 'job title',
    form.department && 'department',
    form.workMode && 'work mode',
    form.place && 'city',
    form.salaryMax && 'salary',
    (form.experienceMin || form.experienceMax) && 'experience',
    form.noticePeriod && 'notice period',
  ].filter((field): field is string => Boolean(field));
}

/** Which fields came from the JD, so the HR checks those and fills the rest. */
function ReadFromJd({ fields }: { fields: string[] }) {
  return (
    <p
      role="status"
      className="mb-5 rounded-control border border-primary-line bg-primary-tint px-3.5 py-3 text-[13px] text-ink-body"
    >
      {fields.length > 0 ? (
        <>
          <span className="font-medium text-ink">Filled in from your JD:</span> {fields.join(', ')}.
          Check each one, fill in the rest, then save.
        </>
      ) : (
        "We couldn't find the details in your JD. Fill them in below, then save."
      )}
    </p>
  );
}

/** A JD for a country no opening can be in yet (2026-10-11). Not a refusal:
 * the HR can still pick an offered country below. */
function CountryNotOfferedYet({ country }: { country: string }) {
  const name = new Intl.DisplayNames(['en'], { type: 'region' }).of(country) ?? country;
  return (
    <p
      role="alert"
      className="mb-5 rounded-control border border-review-line bg-review-tint px-3.5 py-3 text-[13px] text-ink-body"
    >
      <span className="font-medium text-ink">HR Mitra is not available in {name} yet.</span> We will
      reach out to you as soon as it is. Until then, an opening can only be in one of the countries
      below.
    </p>
  );
}
