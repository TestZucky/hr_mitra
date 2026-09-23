/**
 * Every file in a drop, including the ones inside dropped folders.
 *
 * **`dataTransfer.files` does not contain them.** Dropping a folder of CVs puts
 * one entry in that list — the folder — with no type and no bytes, so the card
 * showed a row called "Resumes", sent it, and the server refused it. The copy
 * under the drop zone has promised a folder since the panel was built; this is
 * what makes that true.
 *
 * The entries have to be taken **synchronously**, inside the drop handler: a
 * `DataTransfer` is emptied the moment the event finishes, so anything read
 * after an `await` is gone. Everything up to the first `await` below runs in
 * the handler, which is why `webkitGetAsEntry` is called before anything else.
 *
 * `webkitGetAsEntry` is prefixed and unstandardised, and it is what every
 * browser that can do this implements. Where it is missing, the flat list is
 * still returned, so dropping files keeps working and dropping a folder simply
 * finds nothing.
 */

/** What a CV is allowed to be — the same pair the picker's `accept` names. */
const CV_EXTENSIONS = ['.pdf', '.docx'];

/**
 * Whether to keep a file found by walking a folder.
 *
 * A folder holds `.DS_Store`, a `sources/` of Word originals, whatever else —
 * and forty refused rows is not an upload report anybody reads. A file dropped
 * *directly* is not filtered: somebody chose that one, and the server's reason
 * for refusing it is more useful than this guess.
 */
function looksLikeCv(name: string): boolean {
  const lower = name.toLowerCase();
  return !name.startsWith('.') && CV_EXTENSIONS.some((extension) => lower.endsWith(extension));
}

export async function filesFromDrop(transfer: DataTransfer): Promise<File[]> {
  // Synchronous, before any await: see above.
  const dropped = [...transfer.files];
  const entries = [...transfer.items]
    .filter((item) => item.kind === 'file')
    .map((item) => (item.webkitGetAsEntry ? item.webkitGetAsEntry() : null));

  if (entries.every((entry) => entry === null)) return dropped;

  const found: File[] = [];
  for (const [index, entry] of entries.entries()) {
    if (entry === null) {
      // No entry for this item but the browser still listed the file.
      if (dropped[index]) found.push(dropped[index]);
    } else {
      await collect(entry, found, false);
    }
  }
  return found;
}

async function collect(entry: FileSystemEntry, into: File[], insideFolder: boolean): Promise<void> {
  if (entry.isFile) {
    if (insideFolder && !looksLikeCv(entry.name)) return;
    const file = await new Promise<File | null>((resolve) => {
      (entry as FileSystemFileEntry).file(resolve, () => resolve(null));
    });
    if (file) into.push(file);
    return;
  }
  if (!entry.isDirectory) return;

  // `readEntries` hands back a batch at a time — 100 in Chrome — and signals
  // the end with an empty one. Calling it once reads the first hundred CVs of
  // a folder and silently drops the rest.
  const reader = (entry as FileSystemDirectoryEntry).createReader();
  for (;;) {
    const batch = await new Promise<FileSystemEntry[]>((resolve) => {
      reader.readEntries(resolve, () => resolve([]));
    });
    if (batch.length === 0) return;
    for (const child of batch) await collect(child, into, true);
  }
}

/**
 * The CVs out of a folder chosen with the picker.
 *
 * `webkitdirectory` hands over everything under the folder, `.DS_Store` and
 * all, flat — so this is the same filter the walk above applies, in the one
 * other place a folder can arrive.
 */
export function cvsFromFolder(files: File[]): File[] {
  return files.filter((file) => looksLikeCv(file.name));
}
