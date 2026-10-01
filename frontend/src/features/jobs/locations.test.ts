import { describe, expect, it } from 'vitest';
import { COUNTRIES, PLACE_ALIASES, PLACES_BY_COUNTRY } from './locations';

/** India only at launch (2026-10-01), with every big city and the names
 * people still type for them. */
describe('locations', () => {
  it('offers India only', () => {
    expect(COUNTRIES).toEqual(['India']);
  });

  it('has the major cities, and every old name leads to one on the list', () => {
    const india = PLACES_BY_COUNTRY.India;
    for (const city of [
      'Mumbai',
      'Delhi',
      'Bengaluru',
      'Hyderabad',
      'Chennai',
      'Kolkata',
      'Pune',
      'Ahmedabad',
      'Gurugram',
      'Noida',
      'Jaipur',
      'Lucknow',
      'Indore',
      'Kochi',
      'Chandigarh',
      'Coimbatore',
    ]) {
      expect(india).toContain(city);
    }
    for (const name of Object.values(PLACE_ALIASES)) expect(india).toContain(name);
  });
});
