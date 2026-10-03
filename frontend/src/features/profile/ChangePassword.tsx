import { Check } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/Button';
import { Card, CardHeader } from '@/components/ui/Card';
import { PasswordField } from '@/components/ui/PasswordField';
import { fetchPasswordRules } from '@/features/auth/api';
import { PasswordRules } from '@/features/auth/components/PasswordRules';
import { ApiError } from '@/lib/api';
import { changePassword } from './api';

/**
 * Change your password, on the profile page.
 *
 * **The current password is asked for**, so a session left open on somebody
 * else's screen is not enough to take the account. Saving signs every other
 * device out and keeps this one, which the confirmation says, so nobody is
 * surprised to be asked to sign in on their phone.
 */
export function ChangePassword() {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [rules, setRules] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchPasswordRules(controller.signal)
      .then((answer) => setRules(answer.rules))
      .catch(() => {});
    return () => controller.abort();
  }, []);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setSaved(false);
    setFieldErrors({});
    setFormError(null);
    try {
      await changePassword(current, next);
      setCurrent('');
      setNext('');
      setSaved(true);
    } catch (cause) {
      if (cause instanceof ApiError && cause.fieldErrors.length > 0) {
        setFieldErrors(
          Object.fromEntries(cause.fieldErrors.map(({ field, message }) => [field, message])),
        );
      } else {
        setFormError(
          cause instanceof ApiError ? cause.message : 'Could not change your password. Try again.',
        );
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={save} noValidate>
      <Card className="mt-8 mb-5">
        <CardHeader>Password</CardHeader>
        <div className="grid gap-5 px-5 py-5">
          <PasswordField
            label="Current password"
            autoComplete="current-password"
            value={current}
            onChange={(event) => setCurrent(event.target.value)}
            error={fieldErrors.currentPassword}
            required
          />
          <PasswordField
            label="New password"
            autoComplete="new-password"
            value={next}
            onChange={(event) => setNext(event.target.value)}
            error={fieldErrors.newPassword}
            required
          >
            <PasswordRules rules={rules} password={next} started={next.length > 0} />
          </PasswordField>
        </div>
      </Card>

      {formError && (
        <p role="alert" className="mb-4 text-[13px] text-reject">
          {formError}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={saving || current === '' || next === ''}>
          {saving ? 'Saving…' : 'Change password'}
        </Button>
        {saved && (
          <span role="status" className="flex items-center gap-1.5 text-[13px] text-primary">
            <Check size={14} strokeWidth={2} aria-hidden /> Password changed. Other devices were
            signed out, and we emailed you to confirm.
          </span>
        )}
      </div>
    </form>
  );
}
