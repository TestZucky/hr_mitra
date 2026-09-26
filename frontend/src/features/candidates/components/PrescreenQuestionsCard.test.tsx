import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { ApplicationDetail, PrescreenQuestion } from '@/types';
import { PrescreenQuestionsCard } from './PrescreenQuestionsCard';

/**
 * Questions for a first call with this candidate, written when the HR asks.
 * Worth protecting: nothing is spent until the button is pressed, what comes
 * back is handed to the page, a failure says so without losing the button,
 * and written questions are grouped into the three parts of the call.
 */

const { writePrescreenQuestions } = vi.hoisted(() => ({ writePrescreenQuestions: vi.fn() }));
vi.mock('../api', () => ({ writePrescreenQuestions }));

afterEach(() => writePrescreenQuestions.mockReset());

function renderCard(questions: PrescreenQuestion[] | null) {
  const onWritten = vi.fn();
  render(
    <PrescreenQuestionsCard applicationId="app-1" questions={questions} onWritten={onWritten} />,
  );
  return { onWritten };
}

describe('PrescreenQuestionsCard', () => {
  it('asks for nothing until the button is pressed, then hands the answer to the page', async () => {
    const answered = { id: 'app-1' } as ApplicationDetail;
    writePrescreenQuestions.mockResolvedValue(answered);
    const { onWritten } = renderCard(null);

    expect(writePrescreenQuestions).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Generate questions' }));

    expect(writePrescreenQuestions).toHaveBeenCalledWith('app-1');
    expect(onWritten).toHaveBeenCalledWith(answered);
  });

  it('says what went wrong and keeps the button when the model did not answer', async () => {
    writePrescreenQuestions.mockRejectedValue(
      new ApiError({
        status: 503,
        code: 'QUESTIONS_UNAVAILABLE',
        message: 'We could not write the questions just now. Try again in a minute.',
      }),
    );
    const { onWritten } = renderCard(null);

    await userEvent.click(screen.getByRole('button', { name: 'Generate questions' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'We could not write the questions just now.',
    );
    expect(screen.getByRole('button', { name: 'Generate questions' })).toBeEnabled();
    expect(onWritten).not.toHaveBeenCalled();
  });

  it('groups written questions into HR, communication and technical, and offers new ones', () => {
    renderCard([
      { category: 'TECHNICAL', text: 'How did you tune a slow PostgreSQL query?' },
      { category: 'HR', text: 'What is your notice period?' },
      { category: 'COMMUNICATION', text: 'Explain a service to a product manager.' },
      { category: 'TECHNICAL', text: 'How do you handle duplicate Kafka messages?' },
    ]);

    const parts = screen
      .getAllByRole('heading', { level: 3 })
      .map((heading) => heading.textContent);
    expect(parts).toEqual(['HR', 'Communication', 'Role skills']);
    const technical = screen.getByRole('heading', { name: 'Role skills' }).closest('section');
    expect(within(technical as HTMLElement).getAllByRole('listitem')).toHaveLength(2);
    expect(screen.getByRole('button', { name: 'Regenerate' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Generate questions' })).not.toBeInTheDocument();
  });
});
