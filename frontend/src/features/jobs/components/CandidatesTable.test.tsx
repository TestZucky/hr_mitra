import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { describe, expect, it } from 'vitest';
import { paths } from '@/routes/paths';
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
    matchPercent: null,
    ...overrides,
  };
}

/** Rows navigate, so every render needs somewhere to navigate from — and one
 * test needs somewhere to land. */
function renderTable(ui: React.ReactElement) {
  render(
    <MemoryRouter>
      <Routes>
        <Route path="/" element={ui} />
        <Route path={paths.application(':applicationId')} element={<div>the candidate page</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

function row(text: string): HTMLElement {
  return screen.getByText(text).closest('tr') as HTMLElement;
}

describe('CandidatesTable', () => {
  it('names an unparsed CV by its file, because nothing else names it yet', () => {
    renderTable(<CandidatesTable applications={[application()]} />);

    expect(screen.getByText('priya-sharma-cv.pdf')).toBeInTheDocument();
    expect(within(row('priya-sharma-cv.pdf')).getByText('Waiting to be screened')).toBeVisible();
  });

  it('shows the candidate once the CV has been read, with the file underneath', () => {
    renderTable(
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
    renderTable(<CandidatesTable applications={[application({ status: 'PROCESSING' })]} />);

    expect(within(row('priya-sharma-cv.pdf')).getByText('Screening…')).toBeVisible();
  });

  it('carries the reason a CV could not be read', () => {
    renderTable(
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
    // Experience, location and notice period were all on the fixture-driven
    // design, and none is on this endpoint — a column of em dashes is a
    // promise the product does not keep. Match is: every screening since T39
    // carries its % (D17).
    renderTable(<CandidatesTable applications={[application()]} />);

    const headers = screen.getAllByRole('columnheader').map((header) => header.textContent);
    expect(headers).toEqual(['Candidate', 'Email', 'Phone', 'Match', 'Screening']);
  });

  it('shows each candidate’s match %, and a dash where there is none', () => {
    renderTable(
      <CandidatesTable
        applications={[
          application({ id: 'a', status: 'SCREENED', decision: 'PASS', matchPercent: 86 }),
          application({ id: 'b', status: 'UPLOADED', decision: null, matchPercent: null }),
        ]}
      />,
    );

    expect(screen.getByRole('img', { name: '86% match' })).toBeInTheDocument();
    // Not 0%: a CV nothing has screened has no score, which is not a bad one.
    expect(screen.getByRole('img', { name: 'No match score' })).toBeInTheDocument();
  });

  it('shows the HR’s own verdict over the engine’s, and keeps the engine’s beside it', () => {
    renderTable(
      <CandidatesTable
        applications={[
          application({ candidateName: 'Priya Sharma', status: 'SHORTLISTED', decision: 'REJECT' }),
        ]}
      />,
    );

    // Somebody scanning this list should notice a candidate shortlisted in
    // spite of what the engine said — not have the engine's answer hidden.
    const row = screen.getByText('Priya Sharma').closest('tr') as HTMLElement;
    expect(within(row).getByText('Shortlisted')).toBeVisible();
    expect(within(row).getByText('screened REJECT')).toBeVisible();
  });

  it('opens the candidate, including one whose CV could not be read', async () => {
    // Every row, not only the screened ones: the page is where the reason a CV
    // could not be read is written out, so that is the row an HR most wants to
    // open.
    renderTable(
      <CandidatesTable
        applications={[application({ status: 'FAILED', failureReason: 'No text.' })]}
      />,
    );

    await userEvent.click(row('priya-sharma-cv.pdf'));

    expect(await screen.findByText('the candidate page')).toBeVisible();
  });

  it('says so plainly when no CV has been sent yet', () => {
    renderTable(<CandidatesTable applications={[]} />);

    expect(screen.getByText('No candidates yet')).toBeVisible();
  });
});
