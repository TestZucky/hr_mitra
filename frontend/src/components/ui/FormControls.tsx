import type {
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from 'react';
import { cn } from '@/lib/cn';

const CONTROL =
  'w-full rounded-control border border-line bg-canvas text-ink outline-none transition-colors focus:border-primary';

interface FormFieldProps {
  label: string;
  children: ReactNode;
  className?: string;
  /** What the server said about this field, shown under the control. */
  error?: string;
}

/**
 * Wraps a control in a `<label>` so the caption is associated with it.
 *
 * The error sits inside the label too, so a screen reader reads it as part of
 * the field rather than as a stray sentence somewhere on the page — and
 * `role="alert"` so it is announced when it appears after a failed submit.
 */
export function FormField({ label, children, className, error }: FormFieldProps) {
  return (
    <label className={cn('block', className)}>
      <span className="mb-1.5 block text-[13px] font-medium text-ink">{label}</span>
      {children}
      {error && (
        <span role="alert" className="mt-1 block text-[12px] text-reject">
          {error}
        </span>
      )}
    </label>
  );
}

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn(CONTROL, 'h-9 px-2.5 touch:h-11', className)} {...props} />;
}

export function Select({ className, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select className={cn(CONTROL, 'h-9 px-2.5 touch:h-11', className)} {...props} />;
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={cn(CONTROL, 'resize-y p-2.5 leading-[1.6]', className)} {...props} />;
}
