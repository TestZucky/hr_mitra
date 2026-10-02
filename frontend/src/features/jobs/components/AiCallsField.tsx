import { FormField, NumberField } from '@/components/ui/FormControls';
import { Switch } from '@/components/ui/Switch';
import type { AiCallsValue } from '../aiCalls';
import { MAX_AI_CALL_LIMIT } from '../constants';

/**
 * Whether an opening sends AI phone screens on its own, and how many at most
 * (2026-10-02), as the job page changes them. The opening form asks only the
 * on/off, with the same switch.
 */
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
    <div className="flex flex-col gap-4">
      <Switch
        label="AI phone screen"
        description="A short AI voice call for candidates who pass the CV screen."
        checked={value.enabled}
        onChange={(enabled) => onChange({ ...value, enabled })}
      />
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
