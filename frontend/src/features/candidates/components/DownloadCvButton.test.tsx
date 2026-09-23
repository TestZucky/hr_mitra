import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { DownloadCvButton } from './DownloadCvButton';

/**
 * The CV download.
 *
 * Two things are worth protecting. The link is **asked for on the click**, not
 * with the page: it expires in minutes, and asking is also what makes the audit
 * entry true — a link minted for a page nobody clicked would record a download
 * nobody performed. And a refusal has to be **visible**: a button that silently
 * does nothing on a phone is exactly the failure this shape was chosen to
 * avoid.
 */

const { fetchCvDownload } = vi.hoisted(() => ({ fetchCvDownload: vi.fn() }));
vi.mock('../api', () => ({ fetchCvDownload }));

afterEach(() => fetchCvDownload.mockReset());

function renderCard(goTo = vi.fn()) {
  render(<DownloadCvButton applicationId="app-1" fileName="priya-sharma-cv.pdf" goTo={goTo} />);
  return goTo;
}

describe('DownloadCvButton', () => {
  it('asks for the link only when the CV is actually wanted', () => {
    renderCard();

    // The file is named to a screen reader even though the button has room
    // for two words.
    expect(screen.getByRole('button', { name: 'Download priya-sharma-cv.pdf' })).toBeVisible();
    // Nothing yet: minting one here would be a URL that expires while the tab
    // sits open, and an audit entry for a download nobody performed.
    expect(fetchCvDownload).not.toHaveBeenCalled();
  });

  it('sends the browser to the signed URL it was given', async () => {
    fetchCvDownload.mockResolvedValue({ url: 'https://storage.test/signed', fileName: 'cv.pdf' });
    const goTo = renderCard();

    await userEvent.click(screen.getByRole('button', { name: /download/i }));

    expect(fetchCvDownload).toHaveBeenCalledWith('app-1');
    // Assigned rather than opened in a window: the URL only exists after a
    // round trip, and a window opened after an `await` is no longer part of
    // the user's gesture — which is what mobile Safari blocks.
    await vi.waitFor(() => expect(goTo).toHaveBeenCalledWith('https://storage.test/signed'));
  });

  it('says so when the link could not be fetched, and stays usable', async () => {
    fetchCvDownload.mockRejectedValue(
      new ApiError({ status: 0, code: 'NETWORK_FAILURE', message: 'Could not reach the server.' }),
    );
    const goTo = renderCard();

    await userEvent.click(screen.getByRole('button', { name: /download/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach the server.');
    expect(goTo).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: /download/i })).toBeEnabled();
  });
});
