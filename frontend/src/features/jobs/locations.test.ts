import { describe, expect, it } from 'vitest';
import {
  COUNTRIES,
  countryCoded,
  countryNamed,
  PLACE_ALIASES,
  PLACES_BY_COUNTRY,
} from './locations';

/** India first, with every big city and the names people still type for
 * them, and since 2026-10-07 the major countries abroad, each with a currency. */
describe('locations', () => {
  it('offers India first, and every country its cities', () => {
    expect(COUNTRIES[0]).toBe('India');
    for (const name of COUNTRIES) expect(PLACES_BY_COUNTRY[name]?.length).toBeGreaterThan(0);
  });

  it('pays in the currency of the country, India for an unknown one', () => {
    expect(countryNamed('United Arab Emirates').currency).toBe('AED');
    expect(countryCoded('GB').name).toBe('United Kingdom');
    expect(countryCoded(null).currency).toBe('INR');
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
