import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Job } from '@/types';
import { AiCallsFilter } from './AiCallsFilter';

/**
 * The AI phone screen switch beside an opening's list (2026-10-02).
 *
 * Worth protecting: it says whether calls go out and how many of the limit
 * are used, and a change saves both and hands the saved opening back.
 */

const { changeAiCalls } = vi.hoisted(() => ({ changeAiCalls: vi.fn() }));
vi.mock('../api', () => ({ changeAiCalls }));

const JOB = { id: 'job-1', aiCallsEnabled: true, aiCallLimit: 20 } as Job;

afterEach(() => changeAiCalls.mockReset());

describe('AiCallsFilter', () => {
  it('says how many of the limit are used, or that calls are off', () => {
    const { rerender } = render(<AiCallsFilter job={JOB} used={3} onChanged={vi.fn()} editable />);
    expect(screen.getByText('AI calls on · 3 of 20 used')).toBeVisible();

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

  it('lifts the limit and hands back the saved opening', async () => {
    const saved = { ...JOB, aiCallLimit: null };
    changeAiCalls.mockResolvedValue(saved);
    const onChanged = vi.fn();
    const user = userEvent.setup();
    render(<AiCallsFilter job={JOB} used={3} onChanged={onChanged} editable />);

    await user.click(screen.getByRole('button', { name: /change/i }));
    await user.clear(screen.getByLabelText(/call limit/i));
    await user.click(screen.getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(onChanged).toHaveBeenCalledWith(saved));
    expect(changeAiCalls).toHaveBeenCalledWith('job-1', {
      aiCallsEnabled: true,
      aiCallLimit: null,
    });
  });

  it('offers no change on an opening that cannot change', () => {
    render(<AiCallsFilter job={JOB} used={3} onChanged={vi.fn()} editable={false} />);

    expect(screen.queryByRole('button', { name: /change/i })).not.toBeInTheDocument();
  });
});
