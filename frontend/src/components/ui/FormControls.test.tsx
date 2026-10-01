import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { ComboBox, NumberField } from './FormControls';

/**
 * `NumberField`, for the one thing it exists to do: **hold only numbers**.
 *
 * `type="number"` does not. The HTML spec's "number" is a floating-point
 * literal, so it accepts `e`, `+`, `-` and a second point, which is how the
 * create-opening form came to take `-5` and `1e9` for a salary and send both
 * to the server.
 */

function Harness({ max, decimals }: { max?: number; decimals?: number }) {
  const [value, setValue] = useState('');
  return (
    <label>
      Amount
      <NumberField value={value} onValueChange={setValue} max={max} decimals={decimals} />
    </label>
  );
}

async function typeInto(text: string, props: { max?: number; decimals?: number } = {}) {
  render(<Harness {...props} />);
  const field = screen.getByLabelText('Amount');
  await userEvent.setup().type(field, text);
  return field;
}

describe('NumberField', () => {
  it('drops a minus sign wherever it appears', async () => {
    expect(await typeInto('-18')).toHaveValue('18');
  });

  it('drops letters, including the exponent `type="number"` would have taken', async () => {
    expect(await typeInto('1e9')).toHaveValue('19');
    // `e` is the one that matters: it is the character that makes `type=number`
    // accept something no salary field should.
  });

  it('allows one decimal point and no more', async () => {
    expect(await typeInto('12.5.7', { decimals: 2 })).toHaveValue('12.57');
  });

  it('refuses more decimal places than the column holds', async () => {
    // `numeric(5, 2)`, a third place would be rounded away by the database,
    // which is a number silently becoming a different number.
    expect(await typeInto('12.345', { decimals: 2 })).toHaveValue('12.34');
  });

  it('accepts a half-typed decimal', async () => {
    // `Number('12.')` is 12, so the point is judged on what it will be rather
    // than refused for not being a number yet.
    expect(await typeInto('12.', { decimals: 2 })).toHaveValue('12.');
  });

  it('will not go past the ceiling', async () => {
    // 999.99 is what `numeric(5, 2)` holds, and a figure larger than that is a
    // typo worth refusing as it is typed rather than after a round trip.
    expect(await typeInto('1000', { max: 999.99, decimals: 2 })).toHaveValue('100');
  });

  it('brings up the numeric keypad rather than the full keyboard', async () => {
    render(<Harness />);

    expect(screen.getByLabelText('Amount')).toHaveAttribute('inputmode', 'decimal');
  });
});

describe('ComboBox', () => {
  function Place({ onSubmit }: { onSubmit: () => void }) {
    const [value, setValue] = useState('');
    return (
      <form onSubmit={onSubmit}>
        <label>
          City
          <ComboBox
            value={value}
            onValueChange={setValue}
            suggestions={['Pune', 'Indore', 'Imphal', 'Panipat']}
          />
        </label>
      </form>
    );
  }

  it('narrows the list to what was typed, starts first', async () => {
    render(<Place onSubmit={() => {}} />);
    await userEvent.setup().type(screen.getByLabelText('City'), 'p');

    const shown = screen.getAllByRole('option').map((option) => option.textContent);
    expect(shown).toEqual(['Pune', 'Panipat', 'Imphal']);
  });

  it('finds a place by its old name, so it never looks missing', async () => {
    function Bengaluru() {
      const [value, setValue] = useState('');
      return (
        <label>
          City
          <ComboBox
            value={value}
            onValueChange={setValue}
            suggestions={['Bengaluru', 'Belagavi']}
            aliases={{ Bangalore: 'Bengaluru' }}
          />
        </label>
      );
    }
    render(<Bengaluru />);
    await userEvent.setup().type(screen.getByLabelText('City'), 'banga');

    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Bengaluru',
    ]);
  });

  it('picks with the keyboard without submitting the form', async () => {
    const onSubmit = vi.fn((event: Event) => event.preventDefault());
    render(<Place onSubmit={onSubmit as never} />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText('City'), 'ind');
    await user.keyboard('{ArrowDown}{Enter}');

    expect(screen.getByLabelText('City')).toHaveValue('Indore');
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('takes a place that is not in the list', async () => {
    render(<Place onSubmit={() => {}} />);
    await userEvent.setup().type(screen.getByLabelText('City'), 'Kurukshetra');

    expect(screen.getByLabelText('City')).toHaveValue('Kurukshetra');
  });
});
