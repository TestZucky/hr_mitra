import { use } from 'react';
import { JobPresenceContext, type JobPresence } from './jobPresenceContext';

/** Whether this HR has any openings, and how to say so once you know. */
export function useJobCount(): JobPresence {
  return use(JobPresenceContext);
}
