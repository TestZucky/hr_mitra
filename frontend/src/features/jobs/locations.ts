import type { WorkMode } from '@/types';

/**
 * Where an opening can be, as the form offers it: a country, then a place in it.
 *
 * **The countries are a closed list, the places are not** (2026-10-07). A
 * country is offered only once its currency is known (`app/core/countries.py`
 * on the server, which this mirrors), because the pay is stored in it. The
 * place is a `ComboBox`, so a town that is not here is typed and accepted; the
 * lists exist so the common answer is one pick away. India's covers every
 * state and union territory, down to district towns, because openings are not
 * only in the metros, and old names ("Bangalore") find the current one. The
 * others list their major cities.
 *
 * Kept in the browser rather than fetched: it is a few kilobytes that change
 * about as often as the map does, and the server stores the answer as text.
 */

/** The location a remote opening stores: the work is done from anywhere. */
export const REMOTE = 'Remote';

export const DEFAULT_COUNTRY = 'India';

const INDIA = [
  // Andaman and Nicobar Islands
  'Port Blair',
  // Andhra Pradesh
  'Visakhapatnam',
  'Vijayawada',
  'Guntur',
  'Nellore',
  'Kurnool',
  'Tirupati',
  'Rajahmundry',
  'Kakinada',
  'Kadapa',
  'Anantapur',
  'Eluru',
  'Ongole',
  'Srikakulam',
  'Vizianagaram',
  'Amaravati',
  // Arunachal Pradesh
  'Itanagar',
  // Assam
  'Guwahati',
  'Dibrugarh',
  'Silchar',
  'Jorhat',
  'Tezpur',
  'Nagaon',
  'Tinsukia',
  // Bihar
  'Patna',
  'Gaya',
  'Bhagalpur',
  'Muzaffarpur',
  'Darbhanga',
  'Purnia',
  'Begusarai',
  'Arrah',
  'Bihar Sharif',
  // Chandigarh
  'Chandigarh',
  // Chhattisgarh
  'Raipur',
  'Bhilai',
  'Durg',
  'Bilaspur',
  'Korba',
  'Rajnandgaon',
  // Dadra and Nagar Haveli and Daman and Diu
  'Daman',
  'Silvassa',
  // Delhi
  'Delhi',
  'New Delhi',
  // Goa
  'Panaji',
  'Margao',
  'Vasco da Gama',
  // Gujarat
  'Ahmedabad',
  'Surat',
  'Vadodara',
  'Rajkot',
  'Gandhinagar',
  'Bhavnagar',
  'Jamnagar',
  'Junagadh',
  'Anand',
  'Bharuch',
  'Vapi',
  'Mehsana',
  'Morbi',
  'Gandhidham',
  'Navsari',
  // Haryana
  'Gurugram',
  'Faridabad',
  'Panipat',
  'Ambala',
  'Karnal',
  'Sonipat',
  'Hisar',
  'Rohtak',
  'Panchkula',
  'Yamunanagar',
  'Bahadurgarh',
  'Manesar',
  // Himachal Pradesh
  'Shimla',
  'Dharamshala',
  'Solan',
  'Mandi',
  'Baddi',
  // Jammu and Kashmir
  'Srinagar',
  'Jammu',
  'Anantnag',
  // Jharkhand
  'Ranchi',
  'Jamshedpur',
  'Dhanbad',
  'Bokaro',
  'Hazaribagh',
  'Deoghar',
  // Karnataka
  'Bengaluru',
  'Mysuru',
  'Mangaluru',
  'Hubballi',
  'Dharwad',
  'Belagavi',
  'Kalaburagi',
  'Ballari',
  'Davanagere',
  'Shivamogga',
  'Tumakuru',
  'Udupi',
  'Manipal',
  'Vijayapura',
  // Kerala
  'Thiruvananthapuram',
  'Kochi',
  'Kozhikode',
  'Thrissur',
  'Kollam',
  'Kannur',
  'Kottayam',
  'Palakkad',
  'Alappuzha',
  'Malappuram',
  // Ladakh
  'Leh',
  // Lakshadweep
  'Kavaratti',
  // Madhya Pradesh
  'Indore',
  'Bhopal',
  'Jabalpur',
  'Gwalior',
  'Ujjain',
  'Sagar',
  'Ratlam',
  'Satna',
  'Rewa',
  'Dewas',
  'Pithampur',
  // Maharashtra
  'Mumbai',
  'Navi Mumbai',
  'Thane',
  'Pune',
  'Pimpri-Chinchwad',
  'Nagpur',
  'Nashik',
  'Aurangabad',
  'Solapur',
  'Kolhapur',
  'Amravati',
  'Sangli',
  'Jalgaon',
  'Akola',
  'Latur',
  'Ahmednagar',
  'Nanded',
  'Satara',
  'Ratnagiri',
  'Kalyan',
  'Vasai-Virar',
  'Bhiwandi',
  'Panvel',
  'Chakan',
  // Manipur
  'Imphal',
  // Meghalaya
  'Shillong',
  // Mizoram
  'Aizawl',
  // Nagaland
  'Kohima',
  'Dimapur',
  // Odisha
  'Bhubaneswar',
  'Cuttack',
  'Rourkela',
  'Berhampur',
  'Sambalpur',
  'Puri',
  'Balasore',
  // Puducherry
  'Puducherry',
  // Punjab
  'Ludhiana',
  'Amritsar',
  'Jalandhar',
  'Patiala',
  'Bathinda',
  'Mohali',
  'Pathankot',
  'Hoshiarpur',
  // Rajasthan
  'Jaipur',
  'Jodhpur',
  'Udaipur',
  'Kota',
  'Ajmer',
  'Bikaner',
  'Alwar',
  'Bhilwara',
  'Sikar',
  'Bhiwadi',
  'Neemrana',
  // Sikkim
  'Gangtok',
  // Tamil Nadu
  'Chennai',
  'Coimbatore',
  'Madurai',
  'Tiruchirappalli',
  'Salem',
  'Tiruppur',
  'Erode',
  'Vellore',
  'Tirunelveli',
  'Thoothukudi',
  'Thanjavur',
  'Hosur',
  'Kanchipuram',
  'Sriperumbudur',
  'Nagercoil',
  'Karur',
  // Telangana
  'Hyderabad',
  'Secunderabad',
  'Warangal',
  'Karimnagar',
  'Nizamabad',
  'Khammam',
  'Mahbubnagar',
  // Tripura
  'Agartala',
  // Uttar Pradesh
  'Lucknow',
  'Noida',
  'Greater Noida',
  'Ghaziabad',
  'Kanpur',
  'Agra',
  'Varanasi',
  'Prayagraj',
  'Meerut',
  'Bareilly',
  'Aligarh',
  'Moradabad',
  'Gorakhpur',
  'Saharanpur',
  'Jhansi',
  'Mathura',
  'Ayodhya',
  'Firozabad',
  'Muzaffarnagar',
  // Uttarakhand
  'Dehradun',
  'Haridwar',
  'Roorkee',
  'Haldwani',
  'Rudrapur',
  'Rishikesh',
  // West Bengal
  'Kolkata',
  'Howrah',
  'Durgapur',
  'Asansol',
  'Siliguri',
  'Kharagpur',
  'Haldia',
  'Bardhaman',
  'Darjeeling',
  // Grown cities the first list missed (2026-10-01)
  'Mira-Bhayandar',
  'Zirakpur',
  'Nadiad',
] as const;

/** A country an opening can be in, mirroring `COUNTRIES` in
 * `app/core/countries.py`: its ISO code, what the form calls it, and the
 * currency its pay is in, which follows it and is never typed. */
export interface Country {
  code: string;
  name: string;
  currency: string;
}

export const COUNTRY_LIST: readonly Country[] = [
  { code: 'IN', name: 'India', currency: 'INR' },
  { code: 'AE', name: 'United Arab Emirates', currency: 'AED' },
  { code: 'SA', name: 'Saudi Arabia', currency: 'SAR' },
  { code: 'QA', name: 'Qatar', currency: 'QAR' },
  { code: 'KW', name: 'Kuwait', currency: 'KWD' },
  { code: 'OM', name: 'Oman', currency: 'OMR' },
  { code: 'BH', name: 'Bahrain', currency: 'BHD' },
  { code: 'SG', name: 'Singapore', currency: 'SGD' },
  { code: 'MY', name: 'Malaysia', currency: 'MYR' },
  { code: 'US', name: 'United States', currency: 'USD' },
  { code: 'GB', name: 'United Kingdom', currency: 'GBP' },
  { code: 'CA', name: 'Canada', currency: 'CAD' },
  { code: 'AU', name: 'Australia', currency: 'AUD' },
  { code: 'NZ', name: 'New Zealand', currency: 'NZD' },
  { code: 'DE', name: 'Germany', currency: 'EUR' },
  { code: 'NL', name: 'Netherlands', currency: 'EUR' },
  { code: 'IE', name: 'Ireland', currency: 'EUR' },
  { code: 'FR', name: 'France', currency: 'EUR' },
  { code: 'JP', name: 'Japan', currency: 'JPY' },
];

/** The countries as the dropdown lists them: India first, as most openings
 * are, then the rest by name. */
export const COUNTRIES = [
  DEFAULT_COUNTRY,
  ...COUNTRY_LIST.map((country) => country.name)
    .filter((name) => name !== DEFAULT_COUNTRY)
    .sort((a, b) => a.localeCompare(b)),
];

const BY_NAME = new Map(COUNTRY_LIST.map((country) => [country.name, country]));
const BY_CODE = new Map(COUNTRY_LIST.map((country) => [country.code, country]));

/** The country the form calls `name`, India's for one not on the list. */
export function countryNamed(name: string): Country {
  return BY_NAME.get(name) ?? COUNTRY_LIST[0];
}

/** The country the API calls `code`, India's for none: every opening made
 * before countries is in India. */
export function countryCoded(code: string | null | undefined): Country {
  return BY_CODE.get(code ?? '') ?? COUNTRY_LIST[0];
}

/** The places an opening can be, by country name. */
export const PLACES_BY_COUNTRY: Record<string, readonly string[]> = Object.fromEntries(
  Object.entries({
    India: INDIA,
    'United Arab Emirates': [
      'Dubai',
      'Abu Dhabi',
      'Sharjah',
      'Ajman',
      'Ras Al Khaimah',
      'Fujairah',
      'Al Ain',
    ],
    'Saudi Arabia': ['Riyadh', 'Jeddah', 'Dammam', 'Khobar', 'Mecca', 'Medina', 'Jubail', 'NEOM'],
    Qatar: ['Doha', 'Al Wakrah', 'Lusail', 'Al Khor', 'Ras Laffan'],
    Kuwait: ['Kuwait City', 'Ahmadi', 'Hawalli', 'Farwaniya', 'Jahra'],
    Oman: ['Muscat', 'Salalah', 'Sohar', 'Nizwa', 'Duqm'],
    Bahrain: ['Manama', 'Muharraq', 'Riffa', 'Isa Town'],
    Singapore: ['Singapore'],
    Malaysia: ['Kuala Lumpur', 'Penang', 'Johor Bahru', 'Cyberjaya', 'Petaling Jaya', 'Kuching'],
    'United States': [
      'New York',
      'San Francisco',
      'San Jose',
      'Seattle',
      'Los Angeles',
      'Chicago',
      'Boston',
      'Austin',
      'Dallas',
      'Houston',
      'Atlanta',
      'Washington, D.C.',
      'New Jersey',
      'Phoenix',
      'Denver',
      'Miami',
    ],
    'United Kingdom': [
      'London',
      'Manchester',
      'Birmingham',
      'Edinburgh',
      'Glasgow',
      'Leeds',
      'Bristol',
      'Cambridge',
      'Oxford',
      'Reading',
      'Belfast',
      'Cardiff',
    ],
    Canada: [
      'Toronto',
      'Vancouver',
      'Montreal',
      'Calgary',
      'Ottawa',
      'Edmonton',
      'Mississauga',
      'Brampton',
      'Waterloo',
      'Winnipeg',
    ],
    Australia: ['Sydney', 'Melbourne', 'Brisbane', 'Perth', 'Adelaide', 'Canberra', 'Gold Coast'],
    'New Zealand': ['Auckland', 'Wellington', 'Christchurch', 'Hamilton'],
    Germany: ['Berlin', 'Munich', 'Frankfurt', 'Hamburg', 'Stuttgart', 'Cologne', 'Düsseldorf'],
    Netherlands: ['Amsterdam', 'Rotterdam', 'The Hague', 'Utrecht', 'Eindhoven'],
    Ireland: ['Dublin', 'Cork', 'Galway', 'Limerick'],
    France: ['Paris', 'Lyon', 'Toulouse', 'Marseille', 'Nice', 'Lille'],
    Japan: ['Tokyo', 'Osaka', 'Yokohama', 'Nagoya', 'Fukuoka', 'Kyoto'],
  }).map(([country, places]) => [country, [...places].sort((a, b) => a.localeCompare(b))]),
);

/** Old and other names people still type, each to the name on the list: an
 * HR typing "Bangalore" and finding nothing would think the city is missing. */
export const PLACE_ALIASES: Readonly<Record<string, string>> = {
  Bangalore: 'Bengaluru',
  Bombay: 'Mumbai',
  Madras: 'Chennai',
  Calcutta: 'Kolkata',
  Poona: 'Pune',
  Gurgaon: 'Gurugram',
  Mysore: 'Mysuru',
  Mangalore: 'Mangaluru',
  Hubli: 'Hubballi',
  Gulbarga: 'Kalaburagi',
  Belgaum: 'Belagavi',
  Allahabad: 'Prayagraj',
  Trivandrum: 'Thiruvananthapuram',
  Cochin: 'Kochi',
  Ernakulam: 'Kochi',
  Calicut: 'Kozhikode',
  Baroda: 'Vadodara',
  Vizag: 'Visakhapatnam',
  Pondicherry: 'Puducherry',
  Tirupur: 'Tiruppur',
  Panjim: 'Panaji',
  Goa: 'Panaji',
  Benares: 'Varanasi',
  Banaras: 'Varanasi',
  Gauhati: 'Guwahati',
  Simla: 'Shimla',
  Cawnpore: 'Kanpur',
  Trichy: 'Tiruchirappalli',
  Vizianagram: 'Vizianagaram',
};

/** Where an opening's work is, as a line on screen: "Pune, India (hybrid)",
 * or "Remote". An opening from before work mode was asked shows its place. */
export function whereText(location: string | null, workMode: WorkMode | null): string | null {
  if (workMode === 'REMOTE') return REMOTE;
  if (!location || !workMode) return location;
  return `${location} (${workMode === 'HYBRID' ? 'hybrid' : 'on-site'})`;
}

/** The text stored on the opening: "Pune, India", or "Remote". */
export function locationText(remote: boolean, country: string, place: string): string {
  if (remote) return REMOTE;
  return `${place.trim()}, ${country}`;
}
