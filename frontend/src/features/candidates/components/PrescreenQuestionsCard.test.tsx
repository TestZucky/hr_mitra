import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PrescreenQuestionsCard } from './PrescreenQuestionsCard';

/**
 * Questions for a first call (T39.5): the opening's, grouped into the three
 * parts of the call. Worth protecting is the difference between "not written
 * yet" — which says how to get them — and "still loading", which says nothing
 * rather than a false "none".
 */

describe('PrescreenQuestionsCard', () => {
  it('groups the questions into HR, communication and technical, in that order', () => {
    render(
      <PrescreenQuestionsCard
        questions={[
          { category: 'TECHNICAL', text: 'How did you tune a slow PostgreSQL query?' },
          { category: 'HR', text: 'What is your notice period?' },
          { category: 'COMMUNICATION', text: 'Explain a service to a product manager.' },
          { category: 'TECHNICAL', text: 'How do you handle duplicate Kafka messages?' },
        ]}
      />,
    );

    const parts = screen
      .getAllByRole('heading', { level: 3 })
      .map((heading) => heading.textContent);
    expect(parts).toEqual(['HR', 'Communication', 'Technical']);
    const technical = screen.getByRole('heading', { name: 'Technical' }).closest('section');
    expect(within(technical as HTMLElement).getAllByRole('listitem')).toHaveLength(2);
  });

  it('says how to get questions for an opening that has none yet', () => {
    render(<PrescreenQuestionsCard questions={null} />);

    expect(screen.getByText(/no questions for this opening yet/i)).toBeVisible();
  });

  it('shows nothing while the opening is still loading', () => {
    const { container } = render(<PrescreenQuestionsCard questions={undefined} />);

    expect(container).toBeEmptyDOMElement();
  });
});
