import { Check, ChevronDown } from 'lucide-react';
import {
  useId,
  useState,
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
  /** A sentence under the control when there is no error, what to type, or why. */
  hint?: string;
  /** Marks the caption, so "*" is not the only thing carrying it. */
  required?: boolean;
}

/**
 * Wraps a control in a `<label>` so the caption is associated with it.
 *
 * The error sits inside the label too, so a screen reader reads it as part of
 * the field rather than as a stray sentence somewhere on the page, and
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
 * different widget on every platform, a beige lozenge on one, a flat grey
 * triangle on another, and it is the one element that made the old form look
 * like it came from a different decade than everything beside it.
 */
interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  /** Layout for the wrapper the chevron is positioned against, width, flex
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

/** The popup list every dropdown in a form opens: one look, whichever control
 * owns it, so a combo box and a picker beside it read as the same family. */
const OPTION_LIST =
  'absolute top-full right-0 left-0 z-30 mt-1.5 max-h-64 overflow-y-auto rounded-md border border-line/70 bg-surface p-1 shadow-lg motion-safe:animate-lift-in';

const OPTION =
  'flex cursor-pointer items-center justify-between gap-2 rounded-sm px-2.5 py-2 text-[13px] text-ink-body touch:py-3';

const OPTION_ACTIVE = 'bg-primary-tint text-ink';

/** How many suggestions a combo box shows at once. A long list (every city in a
 * country) is narrowed by typing, not scrolled through. */
const MAX_SHOWN = 50;

function OptionList({
  id,
  options,
  active,
  selected,
  onPick,
  onHover,
}: {
  id: string;
  options: readonly string[];
  active: number;
  selected?: string;
  onPick: (option: string) => void;
  onHover: (index: number) => void;
}) {
  return (
    <ul id={id} role="listbox" className={OPTION_LIST}>
      {options.map((option, index) => (
        <li
          key={option}
          id={`${id}-${index}`}
          role="option"
          aria-selected={option === selected}
          className={cn(OPTION, index === active && OPTION_ACTIVE)}
          // Keeps focus on the control, so picking does not blur and close
          // the list before the click lands.
          onMouseDown={(event) => event.preventDefault()}
          onMouseEnter={() => onHover(index)}
          onClick={(event) => {
            // Inside a `<label>`: without this the click is forwarded to the
            // control and opens the list again.
            event.preventDefault();
            onPick(option);
          }}
        >
          {option}
          {option === selected && (
            <Check size={14} strokeWidth={2.25} aria-hidden className="text-primary" />
          )}
        </li>
      ))}
    </ul>
  );
}

/** The suggestions worth showing for what has been typed: those that start
 * with it first, then those that contain it, then those known by another
 * name that starts with it ("Bangalore" finds Bengaluru). */
function narrowed(
  suggestions: readonly string[],
  typed: string,
  aliases: Readonly<Record<string, string>> = {},
): string[] {
  const query = typed.trim().toLowerCase();
  if (!query) return suggestions.slice(0, MAX_SHOWN);
  const starts = suggestions.filter((item) => item.toLowerCase().startsWith(query));
  const contains = suggestions.filter(
    (item) => !item.toLowerCase().startsWith(query) && item.toLowerCase().includes(query),
  );
  const named = Object.entries(aliases)
    .filter(([alias]) => alias.toLowerCase().startsWith(query))
    .map(([, name]) => name)
    .filter(
      (name) => suggestions.includes(name) && !starts.includes(name) && !contains.includes(name),
    );
  return [...new Set([...starts, ...contains, ...named])].slice(0, MAX_SHOWN);
}

interface ComboBoxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange'> {
  value: string;
  onValueChange: (value: string) => void;
  /** The common answers, offered as you type. Anything else is still accepted. */
  suggestions: readonly string[];
  /** Other names for a suggestion, by that name: typing one offers it. */
  aliases?: Readonly<Record<string, string>>;
}

/**
 * A text field that knows the usual answers.
 *
 * **Not a `Select`.** Job titles and departments are mostly the same few dozen
 * strings and occasionally something nobody could have listed, "Staff SRE,
 * Platform (Contract)", so a closed list would be wrong for the openings that
 * need it most, and a bare text field makes everybody type the common case.
 *
 * **Its own list, not a `<datalist>`.** The browser draws a datalist in its
 * own colours and font, differently on every platform, which is what made the
 * opening form's dropdowns look like three different products.
 */
export function ComboBox({
  value,
  onValueChange,
  suggestions,
  aliases,
  className,
  onBlur,
  onKeyDown,
  ...props
}: ComboBoxProps) {
  const listId = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const shown = open ? narrowed(suggestions, value, aliases) : [];

  const pick = (option: string) => {
    onValueChange(option);
    setOpen(false);
    setActive(-1);
  };

  return (
    <span className="relative block">
      <Input
        role="combobox"
        aria-expanded={shown.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={active >= 0 && shown.length > 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        value={value}
        onChange={(event) => {
          onValueChange(event.target.value);
          setOpen(true);
          setActive(-1);
        }}
        onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)}
        onBlur={(event) => {
          setOpen(false);
          onBlur?.(event);
        }}
        onKeyDown={(event) => {
          onKeyDown?.(event);
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault();
            setOpen(true);
            const count = narrowed(suggestions, value).length;
            if (count === 0) return;
            const step = event.key === 'ArrowDown' ? 1 : -1;
            setActive((index) => (index + step + count) % count);
          } else if (event.key === 'Enter' && open && active >= 0 && shown[active]) {
            // Picks the highlighted one rather than submitting the form.
            event.preventDefault();
            pick(shown[active]);
          } else if (event.key === 'Escape' && open) {
            event.preventDefault();
            setOpen(false);
          }
        }}
        className={className}
        {...props}
      />
      {shown.length > 0 && (
        <OptionList
          id={listId}
          options={shown}
          active={active}
          selected={value}
          onPick={pick}
          onHover={setActive}
        />
      )}
    </span>
  );
}

interface DropdownProps {
  value: string;
  onValueChange: (value: string) => void;
  options: readonly string[];
  /** What the control says while nothing is picked. */
  placeholder?: string;
  disabled?: boolean;
  'aria-invalid'?: boolean;
  /** Its name where no `<label>` wraps it. */
  'aria-label'?: string;
}

/**
 * A closed list, drawn like `ComboBox`'s so the two sit together.
 *
 * `Select` stays for filters and tables, where the native control is fine;
 * this is for a form where it would sit beside a combo box and look like it
 * came from somewhere else. Keyboard: arrows move, Enter or Space picks,
 * Escape closes, and a letter jumps to the first option starting with it.
 */
export function Dropdown({
  value,
  onValueChange,
  options,
  placeholder,
  disabled,
  'aria-invalid': invalid,
  'aria-label': ariaLabel,
}: DropdownProps) {
  const listId = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);

  const show = () => {
    setActive(Math.max(0, options.indexOf(value)));
    setOpen(true);
  };
  const pick = (option: string) => {
    onValueChange(option);
    setOpen(false);
  };

  return (
    <span className="relative block">
      <button
        type="button"
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-haspopup="listbox"
        aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
        aria-invalid={invalid}
        aria-label={ariaLabel}
        disabled={disabled}
        onClick={() => (open ? setOpen(false) : show())}
        onBlur={() => setOpen(false)}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault();
            if (!open) return show();
            const step = event.key === 'ArrowDown' ? 1 : -1;
            setActive((index) => (index + step + options.length) % options.length);
          } else if ((event.key === 'Enter' || event.key === ' ') && open) {
            event.preventDefault();
            if (options[active]) pick(options[active]);
          } else if (event.key === 'Escape' && open) {
            event.preventDefault();
            setOpen(false);
          } else if (event.key.length === 1 && /\S/.test(event.key)) {
            const found = options.findIndex((option) =>
              option.toLowerCase().startsWith(event.key.toLowerCase()),
            );
            if (found < 0) return;
            if (open) setActive(found);
            else onValueChange(options[found]);
          }
        }}
        className={cn(
          CONTROL,
          FIELD_HEIGHT,
          'relative cursor-pointer pr-9 text-left',
          !value && 'text-ink-subtle',
        )}
      >
        <span className="block truncate">{value || placeholder}</span>
        <ChevronDown
          size={15}
          strokeWidth={2}
          aria-hidden
          className={cn(
            'pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-ink-subtle transition-transform',
            open && 'rotate-180',
          )}
        />
      </button>
      {open && (
        <OptionList
          id={listId}
          options={options}
          active={active}
          selected={value}
          onPick={pick}
          onHover={setActive}
        />
      )}
    </span>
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

/** Digits, and at most one point. Nothing else, this is the whole rule. */
const DIGITS = /^\d*\.?\d*$/;

/**
 * A number field that only holds numbers.
 *
 * **`type="number"` does not do this.** It accepts `e`, `+`, `-` and a second
 * point, because the HTML spec's "number" is a floating-point literal, so a
 * salary field built on it takes `-5` and `1e9` and hands both to the server.
 * It also puts spinners on the control that nobody uses and that read as
 * clutter at this size, and scrolling over a focused one silently changes the
 * value.
 *
 * So this is a text field with `inputMode="decimal"`, which is what actually
 * brings up the numeric keypad on a phone, and a change handler that refuses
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
