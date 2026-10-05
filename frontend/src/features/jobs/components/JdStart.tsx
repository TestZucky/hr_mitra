import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import { createDraft } from '../api';
import { JdInput } from './JdInput';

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
      <p className="mt-3 text-[12px] text-ink-muted">
        We read it and fill in the opening&apos;s details for you to check. The more complete your
        JD, the better your screening and interview results.
      </p>
      <div className="mt-5 flex justify-end">
        <Button type="submit" disabled={isSaving}>
          {isSaving ? 'Uploading…' : 'Continue'}
        </Button>
      </div>
    </form>
  );
}
