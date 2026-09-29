/**
 * A finished call's recording, kept in this browser until the server has it
 * (2026-09-29), so a reload or a closed tab does not lose it: the next time the
 * link is opened, it is sent from here.
 *
 * **Best effort, never in the way.** A browser without IndexedDB, a private
 * window, or a full disk just keeps nothing, and the call is sent as before.
 * Keyed by the link's token, which this browser already holds in its address.
 */

export type Recording = { call: Blob; microphone: Blob; questionMarks: number[] };

const DATABASE = 'hr-mitra-interview';
const STORE = 'recordings';

function opened(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function run<T>(
  mode: IDBTransactionMode,
  act: (store: IDBObjectStore) => IDBRequest,
): Promise<T | null> {
  try {
    const database = await opened();
    try {
      return await new Promise<T>((resolve, reject) => {
        const request = act(database.transaction(STORE, mode).objectStore(STORE));
        request.onsuccess = () => resolve(request.result as T);
        request.onerror = () => reject(request.error);
      });
    } finally {
      database.close();
    }
  } catch {
    return null;
  }
}

/** Keep `recording` for `token`, replacing any kept before. */
export async function keepRecording(token: string, recording: Recording): Promise<void> {
  await run('readwrite', (store) => store.put(recording, token));
}

/** The recording kept for `token`, if any. */
export async function keptRecording(token: string): Promise<Recording | null> {
  const found = await run<Recording | undefined>('readonly', (store) => store.get(token));
  return found ?? null;
}

/** Forget the recording kept for `token`: the server has it, or never will. */
export async function forgetRecording(token: string): Promise<void> {
  await run('readwrite', (store) => store.delete(token));
}
