import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { ApplicationSummary } from '@/types';
import { CandidatesTable } from './CandidatesTable';

/**
 * What a row says about a CV, which changes three times on its way through.
 *
 * Before the worker has read it there is no candidate to name, so the file is
 * the handle — a row that said "—" where the name goes would be a row the HR
 * cannot match to anything they uploaded. While it is being screened the row
 * says so rather than showing a blank verdict. And a CV that could not be read
 * carries the worker's reason, because that is the only one the HR can act on.
 */

function application(overrides: Partial<ApplicationSummary> = {}): ApplicationSummary {
  return {
    id: 'app-1',
    cvFileName: 'priya-sharma-cv.pdf',
    status: 'UPLOADED',
    failureReason: null,
    candidateName: null,
    candidateEmail: null,
    candidatePhoneNumber: null,
    decision: null,
    ...overrides,
  };
}

function row(text: string): HTMLElement {
  return screen.getByText(text).closest('tr') as HTMLElement;
}

describe('CandidatesTable', () => {
  it('names an unparsed CV by its file, because nothing else names it yet', () => {
    render(<CandidatesTable applications={[application()]} />);

    expect(screen.getByText('priya-sharma-cv.pdf')).toBeInTheDocument();
    expect(within(row('priya-sharma-cv.pdf')).getByText('Waiting to be screened')).toBeVisible();
  });

  it('shows the candidate once the CV has been read, with the file underneath', () => {
    render(
      <CandidatesTable
        applications={[
          application({
            candidateName: 'Priya Sharma',
            candidateEmail: 'priya@example.test',
            candidatePhoneNumber: '+919820000000',
            status: 'SCREENED',
            decision: 'PASS',
          }),
        ]}
      />,
    );

    const candidate = row('Priya Sharma');
    expect(within(candidate).getByText('priya-sharma-cv.pdf')).toBeVisible();
    expect(within(candidate).getByText('priya@example.test')).toBeVisible();
    expect(within(candidate).getByText('PASS')).toBeVisible();
  });

  it('says a CV is being screened rather than showing a blank verdict', () => {
    render(<CandidatesTable applications={[application({ status: 'PROCESSING' })]} />);

    expect(within(row('priya-sharma-cv.pdf')).getByText('Screening…')).toBeVisible();
  });

  it('carries the reason a CV could not be read', () => {
    render(
      <CandidatesTable
        applications={[
          application({
            status: 'FAILED',
            failureReason: 'We could not read this CV. Try uploading it again.',
          }),
        ]}
      />,
    );

    const failed = row('priya-sharma-cv.pdf');
    expect(within(failed).getByText('Could not be read')).toBeVisible();
    expect(
      within(failed).getByText('— We could not read this CV. Try uploading it again.'),
    ).toBeVisible();
  });

  it('offers no column the API cannot fill', () => {
    // Experience, location, notice period and the headline score were all on
    // the fixture-driven design. None is on this endpoint, and the score is
    // being removed outright (T14.5) — a column of em dashes is a promise the
    // product does not keep.
    render(<CandidatesTable applications={[application()]} />);

    const headers = screen.getAllByRole('columnheader').map((header) => header.textContent);
    expect(headers).toEqual(['Candidate', 'Email', 'Phone', 'Screening']);
  });

  it('says so plainly when no CV has been sent yet', () => {
    render(<CandidatesTable applications={[]} />);

    expect(screen.getByText('No candidates yet')).toBeVisible();
  });
});
