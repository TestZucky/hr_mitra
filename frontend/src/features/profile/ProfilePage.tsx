import { Archive, BadgeCheck, Check, ChevronRight, CircleAlert, Mail } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { Avatar } from '@/components/ui/Avatar';
import { Button } from '@/components/ui/Button';
import { Card, CardHeader } from '@/components/ui/Card';
import { FormField, Input } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { useAuth } from '@/features/auth/useAuth';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import { updateProfile } from './api';
import { ChangePassword } from './ChangePassword';
import { OwnerTools } from './OwnerTools';
import { ProfileStats } from './ProfileStats';

/**
 * Your profile: who the account says you are, and the two things you can
 * change about it.
 *
 * **Called that rather than "settings".** Settings promise knobs, and this
 * product has none to offer yet, what the page holds is a name and a company.
 *
 * **The email is shown and not offered.** It is the login, and moving it would
 * have to prove the new address belongs to whoever typed it before anything
 * changed; a text box that silently could not be saved would be worse than a
 * line of text that says why.
 *
 * **Only what changed is sent.** The form is a PATCH of the fields somebody
 * actually edited, so a save cannot blank a field this page has not heard of,
 * which is the shape that keeps working when the account grows a third one.
 */

/** What is in the boxes. Both strings, including the company: an input's value
 * is a string, and `null` is what an empty one *means*, decided on the way out
 * rather than carried around as a second empty. */
interface Draft {
  name: string;
  companyName: string;
}

export function ProfilePage() {
  const { user, applyUser } = useAuth();

  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  // `RequireAuth` means this page is never reached without one; the check is
  // for the type, not for a state that happens.
  if (!user) return null;

  // The boxes hold the account until somebody types, and the account is what
  // the server last said. Seeding state from a prop in an effect would leave a
  // frame showing the old name after a save.
  const current: Draft = draft ?? { name: user.name, companyName: user.companyName ?? '' };

  const edit = (field: keyof Draft, value: string) => {
    setDraft({ ...current, [field]: value });
    setSaved(false);
    // The message under a box somebody is now fixing is about what they typed
    // before, and it stops being true as they type.
    setFieldErrors((previous) => {
      const next = { ...previous };
      delete next[field];
      return next;
    });
  };

  /** Only the fields that differ from the account. An empty company box is
   * `null`, "I do not have one", rather than a company called "". */
  const changed = () => {
    const changes: { name?: string; companyName?: string | null } = {};
    if (current.name.trim() !== user.name) changes.name = current.name.trim();
    const company = current.companyName.trim() || null;
    if (company !== user.companyName) changes.companyName = company;
    return changes;
  };

  const isDirty = Object.keys(changed()).length > 0;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    const changes = changed();
    // Nothing to send. The API would answer 200 and record nothing, but a
    // request nobody caused is still a request.
    if (Object.keys(changes).length === 0) return;

    setSaving(true);
    setFormError(null);
    setFieldErrors({});
    try {
      const updated = await updateProfile(changes);
      // The shell shows the name, so it hears about this from the answer
      // rather than from a second request.
      applyUser(updated);
      setDraft(null);
      setSaved(true);
    } catch (cause: unknown) {
      if (cause instanceof ApiError && cause.fieldErrors.length > 0) {
        setFieldErrors(
          Object.fromEntries(cause.fieldErrors.map(({ field, message }) => [field, message])),
        );
        return;
      }
      setFormError(
        cause instanceof ApiError ? cause.message : 'Could not save your profile. Try again.',
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-[760px] p-4 sm:p-6 lg:p-10">
      <PageHeader title="Profile" />

      {/* Who the account is, at a glance, before anything to edit. */}
      <Card className="mb-5 flex items-center gap-4 p-5">
        <Avatar name={user.name} size="lg" />
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-[18px] font-semibold tracking-[-0.3px] text-ink">
            {user.name}
          </h2>
          <p className="truncate text-[13px] text-ink-muted">
            {user.companyName ? `${user.companyName} · ${user.email}` : user.email}
          </p>
        </div>
        {user.emailVerified ? (
          <span className="flex shrink-0 items-center gap-1 rounded-full border border-pass-line bg-pass-tint px-2.5 py-0.5 text-[12px] font-medium text-pass">
            <BadgeCheck size={13} strokeWidth={2} aria-hidden /> Verified
          </span>
        ) : (
          <span className="flex shrink-0 items-center gap-1 rounded-full border border-review-line bg-review-tint px-2.5 py-0.5 text-[12px] font-medium text-review">
            <CircleAlert size={13} strokeWidth={2} aria-hidden /> Email not confirmed
          </span>
        )}
      </Card>

      <ProfileStats />

      <form onSubmit={save} noValidate>
        <Card className="mb-5">
          <CardHeader>Account</CardHeader>
          <div className="grid gap-5 px-5 py-5">
            <FormField label="Your name" required error={fieldErrors.name}>
              <Input
                value={current.name}
                onChange={(event) => edit('name', event.target.value)}
                aria-invalid={fieldErrors.name ? true : undefined}
                autoComplete="name"
                maxLength={200}
              />
            </FormField>

            <FormField
              label="Company"
              error={fieldErrors.companyName}
              hint="Optional. Clear it if you have left."
            >
              <Input
                value={current.companyName}
                onChange={(event) => edit('companyName', event.target.value)}
                aria-invalid={fieldErrors.companyName ? true : undefined}
                autoComplete="organization"
                maxLength={200}
                placeholder="Where you work"
              />
            </FormField>

            {/* Shown, not offered. The address is the login, and changing it
                is a verification flow rather than a box on this form, so it
                says so instead of being a field that cannot be saved. */}
            <div className="flex items-start gap-3 rounded-control bg-surface-muted px-4 py-3.5">
              <Mail size={16} strokeWidth={1.75} aria-hidden className="mt-0.5 text-ink-subtle" />
              <div className="min-w-0">
                <div className="text-[13px] text-ink-muted">Work email</div>
                <div className="truncate text-[13.5px] font-medium text-ink">{user.email}</div>
                <p className="mt-1 text-[12px] text-ink-muted">
                  This is how you sign in. Write to us to change it. We have to confirm the new
                  address before anything moves.
                </p>
              </div>
            </div>
          </div>
        </Card>

        {formError && (
          <p role="alert" className="mb-4 text-[13px] text-reject">
            {formError}
          </p>
        )}

        <div className="flex items-center gap-3">
          <Button type="submit" disabled={!isDirty || saving}>
            {saving ? 'Saving…' : 'Save changes'}
          </Button>
          {/* Said once, and gone as soon as anything is typed again, a tick
              that stays on screen stops meaning "just now". */}
          {saved && !isDirty && (
            <span role="status" className="flex items-center gap-1.5 text-[13px] text-primary">
              <Check size={14} strokeWidth={2} aria-hidden /> Saved
            </span>
          )}
        </div>
      </form>

      <ChangePassword />

      {/* Here rather than on the jobs list: the archive is somewhere an HR
          goes occasionally, to undo something, and the list is the screen
          they work in every day. */}
      <Link
        to={paths.archivedJobs}
        className="mt-5 flex items-center gap-3 rounded-md border border-line bg-surface px-5 py-4 text-[13.5px] text-ink transition-colors hover:bg-surface-hover"
      >
        <Archive size={16} strokeWidth={1.75} aria-hidden className="text-ink-subtle" />
        <span className="flex-1">
          Archived openings
          <span className="block text-[12px] text-ink-muted">
            See and restore openings you archived
          </span>
        </span>
        <ChevronRight size={16} strokeWidth={1.75} aria-hidden className="text-ink-subtle" />
      </Link>

      {user.isOwner && <OwnerTools />}
    </div>
  );
}
