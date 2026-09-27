import { vi } from 'vitest';

/**
 * A working `localStorage` for one test. The one this runtime provides has no
 * methods (Node's own global shadows jsdom's), so a test about something the
 * page remembers stubs this instead. `setup.ts` unstubs it after each test.
 */
export function stubLocalStorage(): Storage {
  const values = new Map<string, string>();
  const storage: Storage = {
    get length() {
      return values.size;
    },
    clear: () => values.clear(),
    getItem: (key) => values.get(key) ?? null,
    key: (index) => [...values.keys()][index] ?? null,
    removeItem: (key) => void values.delete(key),
    setItem: (key, value) => void values.set(key, String(value)),
  };
  vi.stubGlobal('localStorage', storage);
  return storage;
}
