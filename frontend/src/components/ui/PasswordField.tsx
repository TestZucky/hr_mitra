import { Eye, EyeOff } from 'lucide-react';
import { useId, useState, type InputHTMLAttributes } from 'react';
import { cn } from '@/lib/cn';
import { Input } from './FormControls';

interface PasswordFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  label: string;
  /** What the server said about this field, shown under the control. */
  error?: string;
  /** Rendered under the control when there is no error — the rules checklist,
   * on signup. */
  children?: React.ReactNode;
  className?: string;
}

/**
 * A password input with a reveal, used on both sign-in and signup.
 *
 * **Not `FormField`.** That wraps its children in the `<label>`, which would
 * put the reveal button inside it — and the input then announces as "Password
 * Show password". The caption points at the input by id instead, so the button
 * is its sibling.
 *
 * The reveal is on sign-in too, and not only on signup. A password typed wrong
 * on the way in is refused with the same message as a password that is simply
 * not the right one, so being able to look at what you typed is the difference
 * between one attempt and three — and on a phone, where the character preview
 * is a single letter that has already gone, it is the difference between
 * signing in and giving up.
 */
export function PasswordField({ label, error, children, className, ...props }: PasswordFieldProps) {
  const [revealed, setRevealed] = useState(false);
  const inputId = useId();

  return (
    <div className={className}>
      <label htmlFor={inputId} className="mb-1.5 block text-[13px] font-medium text-ink">
        {label}
      </label>
      <div className="relative">
        <Input
          id={inputId}
          type={revealed ? 'text' : 'password'}
          aria-invalid={error ? true : undefined}
          className="pr-11"
          {...props}
        />
        <button
          type="button"
          onClick={() => setRevealed((shown) => !shown)}
          aria-label={revealed ? 'Hide password' : 'Show password'}
          aria-pressed={revealed}
          aria-controls={inputId}
          className={cn(
            'absolute inset-y-0 right-0 flex w-11 cursor-pointer items-center justify-center',
            'rounded-r-control text-ink-subtle transition-colors hover:text-ink',
          )}
        >
          {revealed ? (
            <EyeOff size={16} strokeWidth={1.75} />
          ) : (
            <Eye size={16} strokeWidth={1.75} />
          )}
        </button>
      </div>
      {error ? (
        <p role="alert" className="mt-1.5 text-[12px] text-reject">
          {error}
        </p>
      ) : (
        children
      )}
    </div>
  );
}
