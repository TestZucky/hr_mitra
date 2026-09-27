import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { ReportButton } from './ReportButton';

/**
 * Reporting a wrong answer. Worth protecting: **one tap on a reason is a
 * whole report**, nobody has to type, and nothing empty can be sent; and a
 * refusal is shown rather than swallowed.
 */

const { sendReport } = vi.hoisted(() => ({ sendReport: vi.fn() }));
vi.mock('./api', () => ({ sendReport }));

afterEach(() => sendReport.mockReset());

async function openReport() {
  render(<ReportButton topic="CV_SCREENING" subjectId="app-1" />);
  await userEvent.click(screen.getByRole('button', { name: /report a problem/i }));
}

describe('ReportButton', () => {
  it('sends a reason alone, without anything typed', async () => {
    sendReport.mockResolvedValue(undefined);
    await openReport();

    const send = screen.getByRole('button', { name: 'Send report' });
    expect(send).toBeDisabled();

    await userEvent.click(screen.getByRole('button', { name: 'Match is too low' }));
    await userEvent.click(send);

    expect(sendReport).toHaveBeenCalledWith({
      topic: 'CV_SCREENING',
      subjectId: 'app-1',
      reason: 'Match is too low',
      message: undefined,
    });
    expect(await screen.findByText('Thanks, we are on it')).toBeVisible();
  });

  it('says why when the report was refused, and keeps what was written', async () => {
    sendReport.mockRejectedValue(
      new ApiError({ status: 429, code: 'RATE_LIMITED', message: 'Too many requests.' }),
    );
    await openReport();

    await userEvent.type(screen.getByRole('textbox', { name: 'Details' }), 'Python is in the CV');
    await userEvent.click(screen.getByRole('button', { name: 'Send report' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Too many requests.');
    expect(screen.getByRole('textbox', { name: 'Details' })).toHaveValue('Python is in the CV');
  });
});
