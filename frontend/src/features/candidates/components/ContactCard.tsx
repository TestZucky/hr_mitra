import { Check, ChevronDown, Copy, Mail, Phone, type LucideIcon } from 'lucide-react';
import { useState } from 'react';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { MENU_ITEM, Menu } from '@/components/ui/Menu';
import { ReportButton } from '@/features/feedback/ReportButton';
import { cn } from '@/lib/cn';
import type { ApplicationDetail } from '@/types';

/**
 * How to reach the candidate, the email and phone read out of their CV.
 *
 * Links rather than text: an email opens the HR's mail app and a phone number
 * dials on a phone, which is what anybody reading them wants to do next. Each
 * can be copied too, for the HR whose mail lives in a browser tab.
 */
export function ContactCard({
  application,
  className,
}: {
  application: ApplicationDetail;
  className?: string;
}) {
  const { candidateEmail: email, candidatePhoneNumber: phone } = application;

  return (
    <Card className={cn('p-4 sm:p-5', className)}>
      {/* Reportable like the rest of what was read out of the CV: a wrong or
          missing email or phone is the extraction's mistake (2026-10-02). */}
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-[13.5px] font-semibold text-ink">Contact</h2>
        <ReportButton topic="CV_EXTRACTION" subjectId={application.id} className="-my-1" />
      </div>
      {email === null && phone === null ? (
        <p className="text-[12.5px] text-ink-subtle">No contact details were found in the CV.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {email !== null && (
            <ContactRow icon={Mail} href={`mailto:${email}`} value={email} label="email" />
          )}
          {phone !== null && (
            <ContactRow icon={Phone} href={`tel:${phone}`} value={phone} label="phone number" />
          )}
        </ul>
      )}
    </Card>
  );
}

function ContactRow({
  icon: Icon,
  href,
  value,
  label,
}: {
  icon: LucideIcon;
  href: string;
  value: string;
  label: string;
}) {
  const [copied, setCopied] = useState(false);

  const copy = () => {
    void navigator.clipboard?.writeText(value).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };

  return (
    <li className="flex items-center gap-2.5">
      <span className="flex size-7 shrink-0 items-center justify-center rounded-control bg-primary-tint text-primary">
        <Icon size={14} strokeWidth={1.75} aria-hidden />
      </span>
      <a
        href={href}
        className="min-w-0 flex-1 truncate text-[13px] text-ink-body underline-offset-2 hover:text-ink hover:underline"
      >
        {value}
      </a>
      <button
        type="button"
        onClick={copy}
        aria-label={copied ? `Copied ${label}` : `Copy ${label}`}
        className="flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-control text-ink-subtle transition-colors hover:bg-surface-hover hover:text-ink touch:size-11"
      >
        {copied ? <Check size={14} className="text-pass" /> : <Copy size={14} />}
      </button>
    </li>
  );
}

/** The header's Contact button: email or call in one click, from anywhere on
 * the page. Left out when the CV had neither. */
export function ContactButton({ application }: { application: ApplicationDetail }) {
  const { candidateEmail: email, candidatePhoneNumber: phone } = application;
  if (email === null && phone === null) return null;

  return (
    <Menu
      align="below-right"
      trigger={({ ref, ...props }) => (
        <button ref={ref} type="button" className={buttonStyles()} {...props}>
          Contact <ChevronDown size={14} strokeWidth={2} aria-hidden />
        </button>
      )}
    >
      {(close) => (
        <>
          {email !== null && (
            <a role="menuitem" href={`mailto:${email}`} className={MENU_ITEM} onClick={close}>
              <Mail size={15} strokeWidth={1.75} aria-hidden /> Email {email}
            </a>
          )}
          {phone !== null && (
            <a role="menuitem" href={`tel:${phone}`} className={MENU_ITEM} onClick={close}>
              <Phone size={15} strokeWidth={1.75} aria-hidden /> Call {phone}
            </a>
          )}
        </>
      )}
    </Menu>
  );
}
