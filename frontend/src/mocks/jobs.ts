import type { Job } from '@/types';

/**
 * Openings shaped exactly as `GET /jobs` sends them, so the screens that render
 * these render the real thing unchanged when T09a.3b swaps the source.
 *
 * `Paused` used to be one of these. The API has no such status — a job goes
 * draft → open → closed and nothing else — so that fixture is closed now.
 */
export const jobs: Job[] = [
  {
    id: 'j1',
    title: 'Senior Backend Engineer',
    department: 'Engineering',
    location: 'Pune',
    salaryMinLpa: '18.00',
    salaryMaxLpa: '24.00',
    experience: '4–7 years',
    noticePeriod: '60 days',
    status: 'OPEN',
    description:
      'We are looking for a Senior Backend Engineer to join our platform team in Pune. You will design, build, and maintain high-throughput services using Go and PostgreSQL. Experience with distributed systems and cloud infrastructure (AWS/GCP) is essential.',
    jdFileName: null,
    requirementsStatus: 'PENDING',
  },
  {
    id: 'j2',
    title: 'Product Manager',
    department: 'Product',
    location: 'Mumbai',
    salaryMinLpa: '22.00',
    salaryMaxLpa: '30.00',
    experience: '5–9 years',
    noticePeriod: '30 days',
    status: 'OPEN',
    description:
      'Seeking an experienced Product Manager for our Mumbai office to own the roadmap for our core SaaS product. You will work cross-functionally with design, engineering, and sales to define and ship high-impact features.',
    jdFileName: null,
    requirementsStatus: 'PENDING',
  },
  {
    id: 'j3',
    title: 'Frontend Engineer',
    department: 'Engineering',
    location: 'Bengaluru',
    salaryMinLpa: '14.00',
    salaryMaxLpa: '20.00',
    experience: '2–5 years',
    noticePeriod: '30 days',
    status: 'CLOSED',
    description:
      'We need a Frontend Engineer with strong React and TypeScript skills to build our customer-facing dashboard. You will collaborate closely with designers and backend engineers to deliver pixel-perfect, performant UIs.',
    jdFileName: null,
    requirementsStatus: 'PENDING',
  },
  {
    id: 'j4',
    title: 'Data Analyst',
    department: 'Analytics',
    location: 'Pune',
    salaryMinLpa: '10.00',
    salaryMaxLpa: '15.00',
    experience: '2–4 years',
    noticePeriod: '30 days',
    status: 'DRAFT',
    description:
      'Looking for a Data Analyst to join the analytics team. You will work with large datasets, build dashboards in Metabase, and provide actionable insights to the business.',
    jdFileName: null,
    requirementsStatus: 'PENDING',
  },
  {
    id: 'j5',
    title: 'DevOps Engineer',
    department: 'Infrastructure',
    location: 'Bengaluru',
    salaryMinLpa: '20.00',
    salaryMaxLpa: '28.00',
    experience: '4–8 years',
    noticePeriod: '60 days',
    status: 'DRAFT',
    description:
      'Hiring a DevOps Engineer to manage our Kubernetes clusters, CI/CD pipelines, and cloud infrastructure on AWS. Experience with Terraform and Helm is required.',
    jdFileName: null,
    requirementsStatus: 'PENDING',
  },
];
