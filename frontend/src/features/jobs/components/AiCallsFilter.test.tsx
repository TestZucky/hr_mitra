import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Job } from '@/types';
import { AiCallsFilter } from './AiCallsFilter';

/**
 * The AI phone screen switch beside an opening's list (2026-10-02).
 *
 * Worth protecting: it says whether calls go out, and flipping it asks first,
 * says links already emailed stay valid, then saves and hands the saved
 * opening back.
 */

const { changeAiCalls } = vi.hoisted(() => ({ changeAiCalls: vi.fn() }));
vi.mock('../api', () => ({ changeAiCalls }));

const JOB = { id: 'job-1', aiCallsEnabled: true } as Job;

afterEach(() => changeAiCalls.mockReset());

describe('AiCallsFilter', () => {
  it('says how many are used, or that calls are off', () => {
    const { rerender } = render(<AiCallsFilter job={JOB} used={3} onChanged={vi.fn()} editable />);
    expect(screen.getByText('AI calls on · 3 used')).toBeVisible();

    rerender(
      <AiCallsFilter
        job={{ ...JOB, aiCallsEnabled: false }}
        used={3}
        onChanged={vi.fn()}
        editable
      />,
    );
    expect(screen.getByText('AI calls off')).toBeVisible();
  });

  it('asks before turning calls off, then hands back the saved opening', async () => {
    const saved = { ...JOB, aiCallsEnabled: false };
    changeAiCalls.mockResolvedValue(saved);
    const onChanged = vi.fn();
    const user = userEvent.setup();
    render(<AiCallsFilter job={JOB} used={3} onChanged={onChanged} editable />);

    await user.click(screen.getByRole('button', { name: 'Turn off' }));
    const dialog = screen.getByRole('dialog', { name: /turn off ai calls/i });
    expect(dialog).toHaveTextContent('Links already emailed stay valid.');
    expect(changeAiCalls).not.toHaveBeenCalled();

    await user.click(within(dialog).getByRole('button', { name: 'Turn off' }));

    await waitFor(() => expect(onChanged).toHaveBeenCalledWith(saved));
    expect(changeAiCalls).toHaveBeenCalledWith('job-1', false);
  });

  it('offers no change on an opening that cannot change', () => {
    render(<AiCallsFilter job={JOB} used={3} onChanged={vi.fn()} editable={false} />);

    expect(screen.queryByRole('button', { name: /turn/i })).not.toBeInTheDocument();
  });
});
