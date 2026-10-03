import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { Faq } from './Faq';

describe('Faq', () => {
  it('keeps each answer hidden until its question is opened', async () => {
    render(<Faq />);
    const question = screen.getByRole('button', { name: 'How does the AI phone screen work?' });

    expect(question).toHaveAttribute('aria-expanded', 'false');

    await userEvent.click(question);

    expect(question).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(/up to 10 minutes/)).toBeVisible();
  });
});
