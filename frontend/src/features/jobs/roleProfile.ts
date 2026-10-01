import type { RoleProfile } from '@/types';

/** A role's profile before anything is known of it. */
export const EMPTY_PROFILE: RoleProfile = {
  responsibilities: [],
  education: null,
  domain: null,
  seniority: null,
  employmentType: null,
  experienceMaxYears: null,
  languages: [],
  maxNoticeDays: null,
};

/** The profile as the API takes it: blank duties dropped, at most eight. */
export function cleanProfile(profile: RoleProfile): RoleProfile {
  return {
    ...profile,
    responsibilities: profile.responsibilities
      .map((duty) => duty.trim())
      .filter(Boolean)
      .slice(0, 8),
    education: profile.education?.trim() || null,
    domain: profile.domain?.trim() || null,
  };
}
