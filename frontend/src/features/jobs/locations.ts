import type { WorkMode } from '@/types';

/**
 * Where an opening can be, as the form offers it: a country, then a place in it.
 *
 * **Suggestions, not a closed list.** The place is a `ComboBox`, so a town that
 * is not here is typed and accepted; the lists exist so the common answer is
 * one pick away. India's covers every state and union territory, down to
 * district towns, because openings are not only in the metros.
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
] as const;

/** India, and the countries Indian companies most often hire into, each with
 * its main cities. */
export const PLACES_BY_COUNTRY: Record<string, readonly string[]> = {
  India: [...INDIA].sort((a, b) => a.localeCompare(b)),
  Australia: ['Sydney', 'Melbourne', 'Brisbane', 'Perth', 'Adelaide', 'Canberra'],
  Bahrain: ['Manama'],
  Bangladesh: ['Dhaka', 'Chittagong'],
  Canada: ['Toronto', 'Vancouver', 'Montreal', 'Calgary', 'Ottawa', 'Mississauga'],
  France: ['Paris', 'Lyon', 'Toulouse'],
  Germany: ['Berlin', 'Munich', 'Frankfurt', 'Hamburg', 'Stuttgart', 'Cologne'],
  Ireland: ['Dublin', 'Cork'],
  Japan: ['Tokyo', 'Osaka', 'Yokohama'],
  Kenya: ['Nairobi', 'Mombasa'],
  Kuwait: ['Kuwait City'],
  Malaysia: ['Kuala Lumpur', 'Penang', 'Johor Bahru'],
  Nepal: ['Kathmandu', 'Pokhara'],
  Netherlands: ['Amsterdam', 'Rotterdam', 'The Hague', 'Eindhoven'],
  'New Zealand': ['Auckland', 'Wellington', 'Christchurch'],
  Oman: ['Muscat'],
  Qatar: ['Doha'],
  'Saudi Arabia': ['Riyadh', 'Jeddah', 'Dammam'],
  Singapore: ['Singapore'],
  'South Africa': ['Johannesburg', 'Cape Town', 'Durban'],
  'Sri Lanka': ['Colombo'],
  Sweden: ['Stockholm', 'Gothenburg'],
  Switzerland: ['Zurich', 'Geneva', 'Basel'],
  'United Arab Emirates': ['Dubai', 'Abu Dhabi', 'Sharjah'],
  'United Kingdom': ['London', 'Manchester', 'Birmingham', 'Edinburgh', 'Glasgow', 'Leeds'],
  'United States': [
    'New York',
    'San Francisco',
    'Seattle',
    'Austin',
    'Boston',
    'Chicago',
    'Dallas',
    'Los Angeles',
    'Atlanta',
    'San Jose',
    'New Jersey',
    'Washington, D.C.',
  ],
};

/** India first, because most openings are there; the rest by name. A remote
 * role is a work mode, not a country. */
export const COUNTRIES = [
  DEFAULT_COUNTRY,
  ...Object.keys(PLACES_BY_COUNTRY)
    .filter((country) => country !== DEFAULT_COUNTRY)
    .sort((a, b) => a.localeCompare(b)),
];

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
