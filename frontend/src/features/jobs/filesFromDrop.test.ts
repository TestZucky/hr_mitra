import { describe, expect, it } from 'vitest';
import { cvsFromFolder, filesFromDrop } from './filesFromDrop';

/**
 * Dropping a folder of CVs.
 *
 * jsdom has no `webkitGetAsEntry`, so the entries are built here — which is
 * fine, because what is worth testing is this module's own reading of them:
 * that it walks in, keeps reading past the first batch, and throws away the
 * things a folder has in it that are not CVs.
 */

const A_CV = (name: string) => new File(['%PDF-1.7'], name, { type: 'application/pdf' });

function fileEntry(file: File): FileSystemEntry {
  return {
    isFile: true,
    isDirectory: false,
    name: file.name,
    file: (resolve: (file: File) => void) => resolve(file),
  } as unknown as FileSystemEntry;
}

/** A folder that hands back its children in batches, the way Chrome does. */
function folderEntry(name: string, batches: FileSystemEntry[][]): FileSystemEntry {
  let next = 0;
  return {
    isFile: false,
    isDirectory: true,
    name,
    createReader: () => ({
      readEntries: (resolve: (entries: FileSystemEntry[]) => void) => {
        resolve(batches[next] ?? []);
        next += 1;
      },
    }),
  } as unknown as FileSystemEntry;
}

function drop(items: { file: File; entry: FileSystemEntry | null }[]): DataTransfer {
  return {
    files: items.map((item) => item.file),
    items: items.map((item) => ({
      kind: 'file',
      webkitGetAsEntry: () => item.entry,
    })),
  } as unknown as DataTransfer;
}

describe('filesFromDrop', () => {
  it('reads the CVs out of a dropped folder', async () => {
    const folder = new File([], 'resumes');
    const entry = folderEntry('resumes', [
      [fileEntry(A_CV('aarav.pdf')), fileEntry(A_CV('priya.docx'))],
    ]);

    const files = await filesFromDrop(drop([{ file: folder, entry }]));

    // Before this, the drop produced one row called "resumes" that the server
    // then refused — the folder itself, which is all `dataTransfer.files` has.
    expect(files.map((file) => file.name)).toEqual(['aarav.pdf', 'priya.docx']);
  });

  it('keeps reading until the folder says it is done', async () => {
    // `readEntries` returns a batch at a time — 100 in Chrome — so a single
    // call reads the first hundred CVs and silently loses the rest.
    const entry = folderEntry('resumes', [
      [fileEntry(A_CV('one.pdf'))],
      [fileEntry(A_CV('two.pdf'))],
    ]);

    const files = await filesFromDrop(drop([{ file: new File([], 'resumes'), entry }]));

    expect(files.map((file) => file.name)).toEqual(['one.pdf', 'two.pdf']);
  });

  it('walks folders inside folders', async () => {
    const inner = folderEntry('batch-2', [[fileEntry(A_CV('meera.pdf'))]]);
    const outer = folderEntry('resumes', [[fileEntry(A_CV('rohit.pdf')), inner]]);

    const files = await filesFromDrop(drop([{ file: new File([], 'resumes'), entry: outer }]));

    expect(files.map((file) => file.name)).toEqual(['rohit.pdf', 'meera.pdf']);
  });

  it('leaves behind what a folder has in it that is not a CV', async () => {
    const entry = folderEntry('resumes', [
      [
        fileEntry(A_CV('aarav.pdf')),
        fileEntry(new File([], '.DS_Store')),
        fileEntry(new File([], 'notes.txt')),
      ],
    ]);

    const files = await filesFromDrop(drop([{ file: new File([], 'resumes'), entry }]));

    // Forty refused rows is not an upload report anybody reads.
    expect(files.map((file) => file.name)).toEqual(['aarav.pdf']);
  });

  it('does not second-guess a file somebody dropped directly', async () => {
    const chosen = new File([], 'cv.rtf');

    const files = await filesFromDrop(drop([{ file: chosen, entry: fileEntry(chosen) }]));

    // Somebody picked that one. The server's reason for refusing it is more
    // useful than a guess made from the name.
    expect(files.map((file) => file.name)).toEqual(['cv.rtf']);
  });

  it('falls back to the flat list where the entry API is missing', async () => {
    const transfer = {
      files: [A_CV('aarav.pdf')],
      items: [{ kind: 'file' }],
    } as unknown as DataTransfer;

    // Dropping files keeps working; only folders find nothing.
    expect((await filesFromDrop(transfer)).map((file) => file.name)).toEqual(['aarav.pdf']);
  });
});

describe('cvsFromFolder', () => {
  it('keeps the CVs and drops everything else the folder held', () => {
    const picked = [A_CV('aarav.pdf'), new File([], '.DS_Store'), new File([], 'notes.txt')];

    expect(cvsFromFolder(picked).map((file) => file.name)).toEqual(['aarav.pdf']);
  });
});
