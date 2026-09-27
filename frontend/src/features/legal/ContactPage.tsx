import { Check } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router';
import { Button } from '@/components/ui/Button';
import { FormField, Input, Select, Textarea } from '@/components/ui/FormControls';
import { useAuth } from '@/features/auth/useAuth';
import { sendContact, type ContactTopic } from '@/features/feedback/api';
import { ApiError } from '@/lib/api';
import { LegalLayout } from './LegalLayout';

const TOPICS: { value: ContactTopic; label: string }[] = [
  { value: 'GENERAL', label: 'A question or an idea' },
  { value: 'COMPLAINT', label: 'A complaint' },
  { value: 'PRIVACY', label: 'Privacy or my data' },
  { value: 'BILLING', label: 'Plans and payment' },
];

function topicFrom(value: string | null): ContactTopic {
  return TOPICS.find((topic) => topic.value === value)?.value ?? 'GENERAL';
}

/**
 * Write to us. Open to anybody: an HR, a candidate asking about their data,
 * somebody deciding whether to sign up. Signed in, the name and address are
 * already known and filled in.
 *
 * `?topic=PRIVACY` preselects the subject, for links from the policies.
 */
export function ContactPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const [topic, setTopic] = useState<ContactTopic>(topicFrom(params.get('topic')));
  // `null` until edited, so a session that finishes loading after the page
  // has drawn still fills them in.
  const [editedName, setName] = useState<string | null>(null);
  const [editedEmail, setEmail] = useState<string | null>(null);
  const name = editedName ?? user?.name ?? '';
  const email = editedEmail ?? user?.email ?? '';
  const [message, setMessage] = useState('');
  const [state, setState] = useState<'editing' | 'sending' | 'sent'>('editing');
  const [error, setError] = useState<ApiError | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setState('sending');
    setError(null);
    try {
      await sendContact({
        topic,
        name: name.trim() || undefined,
        email: email.trim() || undefined,
        message: message.trim(),
      });
      setState('sent');
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? cause
          : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Could not send. Try again.' }),
      );
      setState('editing');
    }
  };

  return (
    <LegalLayout
      title="Contact us"
      intro="Questions, complaints, or something not working? Every message is read by a person."
    >
      {state === 'sent' ? (
        <div className="rounded-md border border-primary-line bg-primary-tint px-6 py-8 text-center">
          <span className="mx-auto mb-3 flex size-11 items-center justify-center rounded-full bg-surface text-primary">
            <Check size={22} strokeWidth={2.25} aria-hidden />
          </span>
          <h2 className="text-[18px] font-semibold text-ink">Message sent</h2>
          <p className="mt-1.5 text-[14px] text-ink-muted">
            Thank you. We will reply to {email.trim() || 'you'} soon.
          </p>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-5">
          <FormField label="What is it about?">
            <Select value={topic} onChange={(event) => setTopic(topicFrom(event.target.value))}>
              {TOPICS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </FormField>
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField label="Your name">
              <Input
                autoComplete="name"
                maxLength={200}
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </FormField>
            <FormField
              label="Email"
              required
              hint="So we can reply."
              error={error?.fieldError('email')}
            >
              <Input
                type="email"
                autoComplete="email"
                required
                maxLength={320}
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </FormField>
          </div>
          <FormField label="Message" required error={error?.fieldError('message')}>
            <Textarea
              required
              className="min-h-40"
              maxLength={2000}
              value={message}
              onChange={(event) => setMessage(event.target.value)}
            />
          </FormField>
          {error && error.fieldErrors.length === 0 && (
            <p role="alert" className="text-[13px] text-reject">
              {error.message}
            </p>
          )}
          <Button type="submit" disabled={state === 'sending'}>
            {state === 'sending' ? 'Sending…' : 'Send message'}
          </Button>
        </form>
      )}
    </LegalLayout>
  );
}
