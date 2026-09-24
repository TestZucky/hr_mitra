import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { ParsedCandidate } from '@/types';
import { HighlightsCard } from './HighlightsCard';

/**
 * What the CV shows beyond the requirements (T38).
 *
 * Worth protecting: every highlight is shown **with the CV's own words**, so
 * the HR can check "led" against what the candidate actually wrote — and a CV
 * with nothing to show gets no card at all rather than an empty verdict.
 */

function candidate(overrides: Partial<ParsedCandidate> = {}): ParsedCandidate {
  return {
    currentRole: 'Software Engineer',
    location: 'Pune',
    totalExperienceYears: 5,
    skills: ['Go'],
    projects: [],
    achievements: [],
    ...overrides,
  };
}

const REFUNDS = {
  name: 'Refunds rebuild',
  role: 'LED' as const,
  scale: '3M refunds a month',
  technologies: ['Go'],
  outcome: 'cut failed refunds by 60%',
  evidence: 'Led the rebuild of the refunds service in Go, handling 3M refunds a month',
};

describe('HighlightsCard', () => {
  it('shows a project with the candidate’s own part in it and the words it came from', () => {
    render(<HighlightsCard candidate={candidate({ projects: [REFUNDS] })} />);

    expect(screen.getByText('Refunds rebuild')).toBeInTheDocument();
    expect(screen.getByText('Led it')).toBeInTheDocument();
    expect(screen.getByText('3M refunds a month · cut failed refunds by 60%')).toBeInTheDocument();
    expect(screen.getByText(REFUNDS.evidence)).toBeInTheDocument();
  });

  it('quotes the CV’s words without the bullet it wrote them under', () => {
    render(
      <HighlightsCard
        candidate={candidate({ projects: [{ ...REFUNDS, evidence: '- Led the refunds rebuild' }] })}
      />,
    );

    expect(screen.getByText('Led the refunds rebuild')).toBeInTheDocument();
  });

  it('claims no role the CV did not state', () => {
    render(<HighlightsCard candidate={candidate({ projects: [{ ...REFUNDS, role: null }] })} />);

    for (const label of ['Led it', 'Built it', 'Part of the team']) {
      expect(screen.queryByText(label)).not.toBeInTheDocument();
    }
  });

  it('names an achievement’s kind, and quotes the CV only where it adds something', () => {
    render(
      <HighlightsCard
        candidate={candidate({
          achievements: [
            {
              kind: 'HACKATHON',
              description: 'Winner, Smart India Hackathon 2024',
              evidence: 'Winner, Smart India Hackathon 2024',
            },
            {
              kind: 'OPEN_SOURCE',
              description: 'Contributions to pandas',
              evidence: 'Four merged pull requests to the pandas documentation',
            },
          ],
        })}
      />,
    );

    expect(screen.getByText('Hackathon')).toBeInTheDocument();
    // Word for word the same as the description: shown once, not twice.
    expect(screen.getAllByText('Winner, Smart India Hackathon 2024')).toHaveLength(1);
    expect(
      screen.getByText('Four merged pull requests to the pandas documentation'),
    ).toBeInTheDocument();
  });

  it('is not there at all for a CV with nothing to show', () => {
    const { container } = render(<HighlightsCard candidate={candidate()} />);

    expect(container).toBeEmptyDOMElement();
  });
});
