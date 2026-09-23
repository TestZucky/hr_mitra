import { ChevronDown } from 'lucide-react';
import {
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react';
import { cn } from '@/lib/cn';

/**
 * Every input in the product.
 *
 * **The invalid state is on the control, not only under it.** A message in red
 * below a field that still looks untouched is the pattern that makes a long
 * form feel like a server rendering errors at you; a field that is visibly
 * wrong is one the eye finds while scrolling. `aria-invalid` carries the same
 * thing to a screen reader, and the ring is the `:focus-visible` one from
 * `index.css` so no control here can forget it.
 */
const CONTROL =
  'w-full rounded-control border border-line bg-surface text-ink transition-[border-color,box-shadow] duration-150 placeholder:text-ink-subtle hover:border-line-strong focus:border-primary focus:shadow-[0_0_0_3px] focus:shadow-primary-tint focus:outline-none disabled:cursor-not-allowed disabled:bg-surface-muted disabled:text-ink-subtle aria-invalid:border-reject aria-invalid:focus:shadow-reject-tint';

const FIELD_HEIGHT = 'h-10 px-3 touch:h-11';

interface FormFieldProps {
  label: string;
  children: ReactNode;
  className?: string;
  /** What the server said about this field, shown under the control. */
  error?: string;
  /** A sentence under the control when there is no error — what to type, or why. */
  hint?: string;
  /** Marks the caption, so "*" is not the only thing carrying it. */
  required?: boolean;
}

/**
 * Wraps a control in a `<label>` so the caption is associated with it.
 *
 * The error sits inside the label too, so a screen reader reads it as part of
 * the field rather than as a stray sentence somewhere on the page — and
 * `role="alert"` so it is announced when it appears after a failed submit.
 *
 * `hint` is hidden while there is an error: two sentences under one input,
 * one of which is now wrong, is worse than the one that matters.
 */
export function FormField({
  label,
  children,
  className,
  error,
  hint,
  required = false,
}: FormFieldProps) {
  return (
    <label className={cn('block', className)}>
      <span className="mb-1.5 flex items-center gap-1 text-[13px] font-medium text-ink">
        {label}
        {required && (
          <span aria-hidden className="text-reject">
            *
          </span>
        )}
        {/* Spelled out for a screen reader, which would otherwise read the
            asterisk as punctuation or skip it entirely. */}
        {required && <span className="sr-only">(required)</span>}
      </span>
      {children}
      {error ? (
        <span role="alert" className="mt-1.5 block text-[12px] text-reject">
          {error}
        </span>
      ) : (
        hint && <span className="mt-1.5 block text-[12px] text-ink-muted">{hint}</span>
      )}
    </label>
  );
}

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn(CONTROL, FIELD_HEIGHT, className)} {...props} />;
}

/**
 * A select with an arrow that belongs to the design rather than to the
 * operating system.
 *
 * `appearance-none` and a drawn chevron, because the native control renders a
 * different widget on every platform — a beige lozenge on one, a flat grey
 * triangle on another — and it is the one element that made the old form look
 * like it came from a different decade than everything beside it.
 */
interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  /** Layout for the wrapper the chevron is positioned against — width, flex
   * sizing. `className` styles the control itself and cannot do this, because
   * the control no longer is the outermost element. */
  containerClassName?: string;
}

export function Select({ className, containerClassName, ...props }: SelectProps) {
  return (
    <span className={cn('relative block', containerClassName)}>
      <select
        className={cn(CONTROL, FIELD_HEIGHT, 'cursor-pointer appearance-none pr-9', className)}
        {...props}
      />
      <ChevronDown
        size={15}
        strokeWidth={2}
        aria-hidden
        className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-ink-subtle"
      />
    </span>
  );
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={cn(CONTROL, 'resize-y p-3 leading-[1.65]', className)} {...props} />;
}

interface ComboBoxProps extends InputHTMLAttributes<HTMLInputElement> {
  /** The common answers, offered as you type. Anything else is still accepted. */
  suggestions: readonly string[];
}

/**
 * A text field that knows the usual answers.
 *
 * **Not a `Select`.** Job titles and departments are mostly the same twenty
 * strings and occasionally something nobody could have listed — "Staff SRE,
 * Platform (Contract)" — so a closed list would be wrong for the openings that
 * need it most, and a bare text field makes everybody type the common case.
 * A `<datalist>` is both: the browser offers the list and takes anything.
 *
 * It degrades to a plain input where `<datalist>` is unsupported, which is the
 * reason the suggestions are not load-bearing for anything.
 */
export function ComboBox({ suggestions, className, ...props }: ComboBoxProps) {
  const listId = useId();

  return (
    <>
      <Input list={listId} autoComplete="off" className={className} {...props} />
      <datalist id={listId}>
        {suggestions.map((suggestion) => (
          <option key={suggestion} value={suggestion} />
        ))}
      </datalist>
    </>
  );
}

interface NumberFieldProps extends Omit<
  InputHTMLAttributes<HTMLInputElement>,
  'type' | 'onChange'
> {
  value: string;
  onValueChange: (value: string) => void;
  /** Rejected on the way in, not merely refused on submit. */
  max?: number;
  /** How many digits after the point are allowed. 0 for whole numbers. */
  decimals?: number;
}

/** Digits, and at most one point. Nothing else — this is the whole rule. */
const DIGITS = /^\d*\.?\d*$/;

/**
 * A number field that only holds numbers.
 *
 * **`type="number"` does not do this.** It accepts `e`, `+`, `-` and a second
 * point, because the HTML spec's "number" is a floating-point literal — so a
 * salary field built on it takes `-5` and `1e9` and hands both to the server.
 * It also puts spinners on the control that nobody uses and that read as
 * clutter at this size, and scrolling over a focused one silently changes the
 * value.
 *
 * So this is a text field with `inputMode="decimal"` — which is what actually
 * brings up the numeric keypad on a phone — and a change handler that refuses
 * anything but digits and one point. There is no negative to reject, because
 * there is no way to type one.
 */
export function NumberField({
  value,
  onValueChange,
  max,
  decimals = 0,
  className,
  ...props
}: NumberFieldProps) {
  const accept = (next: string): boolean => {
    if (next === '') return true;
    if (!DIGITS.test(next)) return false;
    const [, fraction = ''] = next.split('.');
    if (fraction.length > decimals) return false;
    // `Number('12.')` is 12, so a half-typed decimal is judged on what it will
    // be rather than refused for not being one yet.
    return max === undefined || Number(next) <= max;
  };

  return (
    <Input
      type="text"
      inputMode="decimal"
      value={value}
      onChange={(event) => {
        if (accept(event.target.value)) onValueChange(event.target.value);
      }}
      className={cn('tabular-nums', className)}
      {...props}
    />
  );
}
