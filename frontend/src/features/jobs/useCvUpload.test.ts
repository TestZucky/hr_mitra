import { act, renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { CvUploadResult } from './api';
import { useCvUpload } from './useCvUpload';

/**
 * A batch of CVs on its way to an opening.
 *
 * Three decisions are worth protecting here, and they are all about what the HR
 * is left holding. The server reports each file by its **index in the
 * request**, so a batch sent after some files were already added has to map
 * that index back to the right row — off by one and the screen tells somebody
 * the wrong CV was a duplicate. A retry sends **only what has not landed**,
 * because re-sending an added file would be a second upload of a CV the server
 * would then report as a duplicate. And a request that never came back leaves
 * its files `failed` rather than `rejected`: nothing was judged, so there is
 * something to try again.
 */

const { uploadCvs } = vi.hoisted(() => ({ uploadCvs: vi.fn() }));
vi.mock('./api', () => ({ uploadCvs }));

const MEGABYTE = 1024 * 1024;

function cv(name: string, bytes = 1024): File {
  const file = new File([new Uint8Array(1)], name, { type: 'application/pdf' });
  // `File` computes its own size from the parts, and building a five-megabyte
  // one in a test is five megabytes of work for a number.
  Object.defineProperty(file, 'size', { value: bytes });
  return file;
}

function answering(result: Partial<CvUploadResult>): void {
  uploadCvs.mockResolvedValue({ accepted: [], rejected: [], ...result });
}

afterEach(() => uploadCvs.mockReset());

describe('useCvUpload', () => {
  it('sends the chosen files and marks each one with what the server said', async () => {
    answering({
      accepted: [{ index: 0, fileName: 'priya.pdf', applicationId: 'a1', status: 'UPLOADED' }],
      rejected: [
        {
          index: 1,
          fileName: 'notes.txt',
          code: 'UNSUPPORTED_FILE_TYPE',
          message: 'A CV must be a PDF or a Word (.docx) document.',
        },
      ],
    });

    const { result } = renderHook(() => useCvUpload('job-1'));
    act(() => result.current.add([cv('priya.pdf'), cv('notes.txt')]));
    await act(() => result.current.send());

    expect(uploadCvs).toHaveBeenCalledWith('job-1', [
      expect.objectContaining({ name: 'priya.pdf' }),
      expect.objectContaining({ name: 'notes.txt' }),
    ]);
    expect(result.current.files.map((file) => [file.name, file.state])).toEqual([
      ['priya.pdf', 'added'],
      ['notes.txt', 'rejected'],
    ]);
    // The server's own words, shown as they are.
    expect(result.current.files[1].problem).toBe('A CV must be a PDF or a Word (.docx) document.');
    expect(result.current.addedCount).toBe(1);
  });

  it('maps the outcome by position in the request, not by position in the list', async () => {
    // The first file is already added, so the second batch sends one file and
    // the server calls it index 0. A screen that read that as "the first row"
    // would tell the HR the wrong CV was refused.
    answering({
      accepted: [{ index: 0, fileName: 'a.pdf', applicationId: 'a1', status: 'UPLOADED' }],
    });
    const { result } = renderHook(() => useCvUpload('job-1'));
    act(() => result.current.add([cv('a.pdf')]));
    await act(() => result.current.send());

    answering({
      rejected: [
        {
          index: 0,
          fileName: 'b.pdf',
          code: 'DUPLICATE_FILE',
          message: 'This CV has already been sent to this opening.',
        },
      ],
    });
    act(() => result.current.add([cv('b.pdf')]));
    await act(() => result.current.send());

    expect(result.current.files.map((file) => [file.name, file.state])).toEqual([
      ['a.pdf', 'added'],
      ['b.pdf', 'rejected'],
    ]);
  });

  it('sends only what has not landed when a failed batch is tried again', async () => {
    answering({
      accepted: [{ index: 0, fileName: 'a.pdf', applicationId: 'a1', status: 'UPLOADED' }],
      rejected: [{ index: 1, fileName: 'b.pdf', code: 'DUPLICATE_FILE', message: 'Already sent.' }],
    });
    const { result } = renderHook(() => useCvUpload('job-1'));
    act(() => result.current.add([cv('a.pdf'), cv('b.pdf')]));
    await act(() => result.current.send());

    act(() => result.current.add([cv('c.pdf')]));
    expect(result.current.pendingCount).toBe(1);

    answering({
      accepted: [{ index: 0, fileName: 'c.pdf', applicationId: 'a2', status: 'UPLOADED' }],
    });
    await act(() => result.current.send());

    // Neither the added file nor the one the server refused goes up again.
    expect(uploadCvs).toHaveBeenLastCalledWith('job-1', [
      expect.objectContaining({ name: 'c.pdf' }),
    ]);
    expect(result.current.addedCount).toBe(2);
  });

  it('leaves a batch the request never answered as failed, not rejected', async () => {
    uploadCvs.mockRejectedValue(
      new ApiError({
        status: 0,
        code: 'NETWORK_FAILURE',
        message: 'Could not reach the server. Check your connection and try again.',
      }),
    );

    const { result } = renderHook(() => useCvUpload('job-1'));
    act(() => result.current.add([cv('a.pdf'), cv('b.pdf')]));
    await act(() => result.current.send());

    // Nothing was judged, so there is something to try again — and the rows
    // stay pending, which is what makes the upload button offer to.
    expect(result.current.files.every((file) => file.state === 'failed')).toBe(true);
    expect(result.current.pendingCount).toBe(2);
    // One refusal covers the whole request, so it is carried once rather than
    // repeated on every row it applies to.
    expect(result.current.files.every((file) => file.problem === undefined)).toBe(true);
    expect(result.current.error?.code).toBe('NETWORK_FAILURE');
  });

  it('refuses an oversized file before it is ever sent, and keeps the rest', async () => {
    answering({
      accepted: [{ index: 0, fileName: 'small.pdf', applicationId: 'a1', status: 'UPLOADED' }],
    });

    const { result } = renderHook(() => useCvUpload('job-1'));
    act(() => result.current.add([cv('huge.pdf', 6 * MEGABYTE), cv('small.pdf')]));

    expect(result.current.files[0].state).toBe('rejected');
    expect(result.current.files[0].problem).toContain('5 MB');
    expect(result.current.pendingCount).toBe(1);

    await act(() => result.current.send());
    expect(uploadCvs).toHaveBeenCalledWith('job-1', [
      expect.objectContaining({ name: 'small.pdf' }),
    ]);
  });

  it('will not send a batch heavier than one request may carry', async () => {
    const { result } = renderHook(() => useCvUpload('job-1'));
    // Eleven files of five megabytes: each one is allowed, the batch is not.
    act(() =>
      result.current.add(
        Array.from({ length: 11 }, (_, index) => cv(`cv-${index}.pdf`, 5 * MEGABYTE)),
      ),
    );

    expect(result.current.batchProblem).toContain('50 MB');
    await act(() => result.current.send());

    // Said before the upload rather than after fifty megabytes of it.
    expect(uploadCvs).not.toHaveBeenCalled();
  });

  it('will not send more files than one request may carry', async () => {
    const { result } = renderHook(() => useCvUpload('job-1'));
    act(() => result.current.add(Array.from({ length: 101 }, (_, i) => cv(`cv-${i}.pdf`))));

    expect(result.current.batchProblem).toContain('100');
    await act(() => result.current.send());

    expect(uploadCvs).not.toHaveBeenCalled();
  });

  it('drops a chosen file that is removed, and stops counting it', () => {
    const { result } = renderHook(() => useCvUpload('job-1'));
    act(() => result.current.add([cv('a.pdf'), cv('b.pdf')]));

    act(() => result.current.remove(result.current.files[0].key));

    expect(result.current.files.map((file) => file.name)).toEqual(['b.pdf']);
    expect(result.current.pendingCount).toBe(1);
  });

  it('sends nothing when there is nothing pending', async () => {
    const { result } = renderHook(() => useCvUpload('job-1'));

    await act(() => result.current.send());

    expect(uploadCvs).not.toHaveBeenCalled();
  });
});
