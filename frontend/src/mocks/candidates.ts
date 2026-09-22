import type { Candidate } from '@/types';

/**
 * Candidates for the screens that still run on fixtures — the candidate detail
 * page (T19 rebuilds it on applications) and the calls page (E4).
 *
 * **The job detail page no longer reads these** (T14.4): it asks the API, and
 * the `jobId` below is only what keeps the two fixture-driven screens hanging
 * together until their own stories arrive.
 *
 * The screenings are written in the shape `cv_screenings` stores and T17 will
 * produce — a decision, what matched with the words it matched on, what is
 * missing, what could not be told, and a plain reason. **No score**, which is
 * the point of T14.5. The first three are the TDD's own worked examples: a PASS
 * with AWS missing, a REJECT on experience, and a REVIEW where the CV does not
 * say enough.
 */
export const candidates: Candidate[] = [
  {
    id: 'c1',
    jobId: 'j1',
    name: 'Rahul Sharma',
    email: 'rahul.sharma@gmail.com',
    phone: '+91 98201 34567',
    experienceYears: 6,
    currentRole: 'Backend Engineer',
    currentCompany: 'Flipkart',
    location: 'Pune',
    screeningStatus: 'PASS',
    noticePeriod: '60 days',
    currentCTC: '16 LPA',
    expectedCTC: '22 LPA',
    screening: {
      decision: 'PASS',
      matchedRequirements: [
        {
          label: '4 years experience',
          evidence: 'Backend Engineer at Flipkart since 2019, previously at Browserstack',
        },
        { label: 'Python', evidence: 'Python, Go, PostgreSQL, Redis, Kafka' },
        { label: 'REST APIs', evidence: 'Designed and owned the partner-facing REST API' },
        { label: 'FastAPI', evidence: 'Rewrote the catalogue service in FastAPI' },
        { label: 'SQL', evidence: 'PostgreSQL schema design and query tuning' },
        { label: 'Pune', evidence: 'Pune, Maharashtra' },
      ],
      missingRequirements: [{ label: 'AWS', evidence: null }],
      uncertainRequirements: [],
      reason:
        'Candidate meets the minimum experience and required backend skills. AWS is preferred, not mandatory.',
    },
    callId: 'call1',
  },
  {
    id: 'c2',
    jobId: 'j1',
    name: 'Neha Joshi',
    email: 'neha.joshi@outlook.com',
    phone: '+91 90001 23456',
    experienceYears: 5,
    currentRole: 'Software Engineer II',
    currentCompany: 'Swiggy',
    location: 'Bengaluru',
    screeningStatus: 'REVIEW',
    noticePeriod: '30 days',
    currentCTC: '14 LPA',
    expectedCTC: '20 LPA',
    screening: {
      decision: 'REVIEW',
      matchedRequirements: [
        { label: 'Python', evidence: 'Python and Java across order and payments services' },
        { label: 'REST APIs', evidence: 'Built internal REST services on the orders platform' },
        { label: 'AWS', evidence: 'Services deployed on AWS ECS' },
      ],
      missingRequirements: [],
      uncertainRequirements: [
        {
          label: '4 years experience',
          evidence: 'Software Engineer II, Swiggy — no dates given for earlier roles',
        },
        { label: 'FastAPI', evidence: 'Mentions "Python web frameworks" without naming one' },
      ],
      reason:
        'CV mentions Python development but does not clearly establish the candidate’s total professional experience.',
    },
  },
  {
    id: 'c3',
    jobId: 'j1',
    name: 'Amit Patel',
    email: 'amit.patel91@gmail.com',
    phone: '+91 77001 87654',
    experienceYears: 3,
    currentRole: 'Junior Developer',
    currentCompany: 'Infosys',
    location: 'Mumbai',
    screeningStatus: 'REJECT',
    noticePeriod: '90 days',
    currentCTC: '8 LPA',
    expectedCTC: '18 LPA',
    screening: {
      decision: 'REJECT',
      matchedRequirements: [
        { label: 'SQL', evidence: 'Oracle and PL/SQL across two enterprise projects' },
      ],
      missingRequirements: [
        { label: 'Python', evidence: null },
        { label: 'FastAPI', evidence: null },
        { label: 'AWS', evidence: null },
      ],
      uncertainRequirements: [],
      // The TDD's rejection example: one hard requirement, stated plainly, and
      // nothing about the candidate as a person.
      reason: 'Candidate has 2.1 years of experience. The job requires a minimum of 4 years.',
    },
  },
  {
    id: 'c4',
    jobId: 'j1',
    name: 'Karan Mehta',
    email: 'karan.mehta@yahoo.in',
    phone: '+91 99100 56789',
    experienceYears: 7,
    currentRole: 'Principal Engineer',
    currentCompany: 'Razorpay',
    location: 'Bengaluru',
    screeningStatus: 'PASS',
    noticePeriod: '60 days',
    currentCTC: '28 LPA',
    expectedCTC: '32 LPA',
    screening: {
      decision: 'PASS',
      matchedRequirements: [
        { label: '4 years experience', evidence: '7 years building payment infrastructure' },
        { label: 'Python', evidence: 'Go and Python services at Razorpay' },
        { label: 'REST APIs', evidence: 'Owned the merchant payouts API' },
        { label: 'SQL', evidence: 'PostgreSQL, including partitioning and replication' },
        { label: 'AWS', evidence: 'AWS across compute, queues and storage' },
      ],
      missingRequirements: [{ label: 'FastAPI', evidence: null }],
      uncertainRequirements: [{ label: 'Pune', evidence: 'Bengaluru — no relocation stated' }],
      reason:
        'Every required skill is evidenced and the experience is well above the minimum. FastAPI is preferred and not shown, and the CV does not say whether relocation to Pune is possible.',
    },
  },
  {
    id: 'c5',
    jobId: 'j1',
    name: 'Ananya Iyer',
    email: 'ananya.iyer@gmail.com',
    phone: '+91 88005 43210',
    experienceYears: 5,
    currentRole: 'Backend Developer',
    currentCompany: 'Freshworks',
    location: 'Pune',
    screeningStatus: 'Pending',
    noticePeriod: '45 days',
    currentCTC: '15 LPA',
    expectedCTC: '21 LPA',
    // Nothing has screened this CV yet, which is a real state and not an empty
    // result: the card says so rather than showing a decision nobody made.
    screening: null,
  },
  {
    id: 'c6',
    jobId: 'j2',
    name: 'Vikram Nair',
    email: 'vikram.nair@gmail.com',
    phone: '+91 98765 01234',
    experienceYears: 8,
    currentRole: 'Senior Product Manager',
    currentCompany: 'Zomato',
    location: 'Mumbai',
    screeningStatus: 'PASS',
    noticePeriod: '30 days',
    currentCTC: '25 LPA',
    expectedCTC: '29 LPA',
    screening: {
      decision: 'PASS',
      matchedRequirements: [
        { label: '5 years experience', evidence: '8 years in product, last 3 at Zomato' },
        {
          label: 'Consumer product',
          evidence: 'Owned the restaurant partner product end to end',
        },
        { label: 'Mumbai', evidence: 'Mumbai, Maharashtra' },
      ],
      missingRequirements: [{ label: 'B2B SaaS', evidence: null }],
      uncertainRequirements: [],
      reason:
        'Meets the experience and product-ownership requirements. B2B SaaS is preferred and the background is consumer, which is a note rather than a refusal.',
    },
    callId: 'call2',
  },
  {
    id: 'c7',
    jobId: 'j2',
    name: 'Divya Reddy',
    email: 'divya.reddy@outlook.com',
    phone: '+91 96300 23456',
    experienceYears: 6,
    currentRole: 'Product Manager',
    currentCompany: 'Chargebee',
    location: 'Chennai',
    screeningStatus: 'PASS',
    noticePeriod: '60 days',
    currentCTC: '22 LPA',
    expectedCTC: '27 LPA',
    screening: {
      decision: 'PASS',
      matchedRequirements: [
        { label: '5 years experience', evidence: '6 years of product management' },
        { label: 'B2B SaaS', evidence: 'Product Manager at Chargebee, SaaS billing' },
      ],
      missingRequirements: [],
      uncertainRequirements: [{ label: 'Mumbai', evidence: 'Chennai — relocation not stated' }],
      reason:
        'Experience and domain are both evidenced and match the opening closely. The CV does not say whether relocation to Mumbai is possible.',
    },
  },
];
