import { Dropdown, FormField, NumberField } from '@/components/ui/FormControls';
import type { AiCallsValue } from '../aiCalls';
import { MAX_AI_CALL_LIMIT } from '../constants';

/**
 * Whether an opening sends AI phone screens on its own, and how many at most
 * (2026-10-02). One control for the opening form and the job page's dialog,
 * so both ask the same question in the same words.
 */

const ON = 'On';
const OFF = 'Off, I will call them myself';

export function AiCallsField({
  value,
  onChange,
  limitError,
}: {
  value: AiCallsValue;
  onChange: (value: AiCallsValue) => void;
  limitError?: string;
}) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 [&>*]:min-w-0">
      <FormField label="Send AI phone screens">
        <Dropdown
          value={value.enabled ? ON : OFF}
          options={[ON, OFF]}
          onValueChange={(picked) => onChange({ ...value, enabled: picked === ON })}
        />
      </FormField>
      {value.enabled && (
        <FormField
          label="Call limit for this opening"
          error={limitError}
          hint="Optional. Once reached, candidates wait in the telephonic round for you to call them."
        >
          <NumberField
            value={value.limit}
            onValueChange={(limit) => onChange({ ...value, limit })}
            max={MAX_AI_CALL_LIMIT}
            placeholder="No limit"
            aria-invalid={limitError ? true : undefined}
          />
        </FormField>
      )}
    </div>
  );
}
