/** "5 minutes", "40 seconds" — rounded up, because telling somebody to come back
 * in 4 minutes when it is really 4 and a half sends them back to a refusal. */
export function waitFor(seconds: number): string {
  if (seconds < 60) return `${Math.ceil(seconds)} seconds`;
  const minutes = Math.ceil(seconds / 60);
  return minutes === 1 ? 'a minute' : `${minutes} minutes`;
}
