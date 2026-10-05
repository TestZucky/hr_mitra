import { Check } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import { createDraft } from '../api';
import { JdInput } from './JdInput';

/**
 * What a JD should say for the screening and the phone screen to work well
 * (2026-10-05). The more of these it has, the more of the form is filled in
 * and the more a CV is checked against; nothing missing is ever made up, so
 * the list is how a short description gets better, from the HR.
 */
const DATA_POINTS = [
  'Job title',
  'City, and on-site, hybrid or remote',
  'Salary, a month or a year',
  'Years of experience',
  'Main duties',
  'Must-have skills',
  'Good-to-have skills',
  'Notice period or joining date',
  'Languages needed',
] as const;

/**
 * The first step of a new opening (JD-first, 2026-10-05): the job description,
 * and nothing else.
 *
 * A document or a few typed lines. Either opens a draft, which is read once
 * (the one model call every JD gets) and comes back with its form filled in,
 * on the setup page, for the HR to check. The HR types only what the JD did
 * not say, and a draft walked away from uses up none of the free plan.
 */
export function JdStart() {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (file === null && text.trim() === '') {
      setError('Attach the job description, or type a few lines about the role.');
      return;
    }

    setIsSaving(true);
    setError(null);
    try {
      const job = await createDraft(file ? { file } : { description: text.trim() });
      navigate(paths.jobSetup(job.id));
    } catch (cause) {
      setIsSaving(false);
      setError(
        cause instanceof ApiError
          ? (cause.fieldError('file') ?? cause.message)
          : 'Something went wrong.',
      );
    }
  };

  return (
    <form onSubmit={handleSubmit} noValidate>
      <JdInput
        file={file}
        onFileChange={setFile}
        text={text}
        onTextChange={setText}
        error={error ?? undefined}
        placeholder="Paste the job description, or just a few lines: “Need a home cook in Baner, Pune. ₹25,000 a month, 3+ years.”"
      />
      <DataPoints />
      <div className="mt-5 flex justify-end">
        <Button type="submit" disabled={isSaving}>
          {isSaving ? 'Uploading…' : 'Continue'}
        </Button>
      </div>
    </form>
  );
}

/** Under the box: what to include, said before the HR writes, not after. */
function DataPoints() {
  return (
    <div className="mt-4 rounded-control border border-line bg-surface-muted px-4 py-3.5">
      <p className="text-[13px] font-medium text-ink">For the best results, include:</p>
      <ul className="mt-2 grid gap-x-6 gap-y-1 text-[12.5px] text-ink-body sm:grid-cols-2">
        {DATA_POINTS.map((point) => (
          <li key={point} className="flex items-start gap-1.5">
            <Check
              size={13}
              strokeWidth={2.25}
              aria-hidden
              className="mt-[3px] shrink-0 text-primary"
            />
            {point}
          </li>
        ))}
      </ul>
      <p className="mt-2.5 text-[12px] text-ink-muted">
        We fill in the opening from what you give us, for you to check. Anything missing, you can
        add on the next step; nothing is made up.
      </p>
    </div>
  );
}
