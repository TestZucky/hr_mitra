import type { Call } from '@/types';

export const calls: Call[] = [
  {
    id: 'call1',
    candidateId: 'c1',
    jobId: 'j1',
    status: 'Completed',
    durationSeconds: 847,
    score: 82,
    summary:
      'Rahul demonstrated strong technical depth in distributed systems and Go. He articulated his experience at Flipkart clearly, described a challenging incident involving a Kafka consumer lag issue and how he resolved it. Communication is confident and clear. Recommend proceeding.',
    transcript: [
      {
        speaker: 'AI',
        text: 'Hi Rahul, thanks for taking the time. I am going to ask you a few questions about your background and the role. Ready to begin?',
      },
      { speaker: 'Candidate', text: 'Yes, absolutely. Go ahead.' },
      {
        speaker: 'AI',
        text: 'Can you walk me through your current role at Flipkart and what your day-to-day looks like?',
      },
      {
        speaker: 'Candidate',
        text: 'Sure. I am a Backend Engineer on the Seller Platform team. We handle everything from seller onboarding to order management. Day-to-day I spend time on system design discussions, code reviews, and shipping features. We use Go for most new services and Python for some older systems.',
      },
      {
        speaker: 'AI',
        text: 'Tell me about a technically challenging problem you solved in the last year.',
      },
      {
        speaker: 'Candidate',
        text: 'We had a Kafka consumer lag issue during peak sale days. Messages were piling up because our consumer group was not scaling fast enough. I redesigned the partition strategy and implemented a dynamic scaler using Kubernetes HPA with a custom metric. Brought the lag from 4 million messages to near-zero within 40 minutes.',
      },
      { speaker: 'AI', text: 'Impressive. Why are you looking to move from Flipkart?' },
      {
        speaker: 'Candidate',
        text: 'I have been at Flipkart for 4 years and learned a lot. I want to work at a smaller company where I can have more ownership and see the direct impact of my work. I am also interested in building out new systems rather than maintaining large legacy ones.',
      },
      { speaker: 'AI', text: 'What is your notice period and expected CTC?' },
      {
        speaker: 'Candidate',
        text: '60 days notice. I am expecting around 22 LPA. I am flexible if there is a strong opportunity.',
      },
    ],
    scheduledAt: '2026-09-15T10:00:00',
  },
  {
    id: 'call2',
    candidateId: 'c6',
    jobId: 'j2',
    status: 'Completed',
    durationSeconds: 1020,
    score: 79,
    summary:
      'Vikram showed good strategic thinking and product sense. He was articulate about his Zomato experience but struggled slightly when asked about B2B-specific challenges. Overall a positive conversation with good energy. Would benefit from a deeper follow-up on enterprise customer dynamics.',
    transcript: [
      {
        speaker: 'AI',
        text: 'Hi Vikram, thanks for making time. Let us dive straight in — can you tell me about your role at Zomato and what you own there?',
      },
      {
        speaker: 'Candidate',
        text: 'Hi, of course. I own the restaurant partner experience at Zomato — basically everything the restaurant sees from the moment they onboard to how they manage orders, menus, and payouts. It is a critical surface because unhappy partners directly affect supply.',
      },
      {
        speaker: 'AI',
        text: 'Interesting. How do you think about the differences between building for consumers versus B2B customers like in a SaaS product?',
      },
      {
        speaker: 'Candidate',
        text: 'That is a great question. Consumers are more emotional, more impulsive. B2B buyers are deliberate — they care about ROI, reliability, support. I have actually managed restaurant partners who behave closer to B2B customers, so I have some exposure. But I would be honest — pure B2B SaaS is something I am eager to learn more about.',
      },
      {
        speaker: 'AI',
        text: 'What does your product process look like — from problem discovery to shipping?',
      },
      {
        speaker: 'Candidate',
        text: 'I start with user research — we do weekly calls with restaurant owners. Then I frame the problem in a one-pager, prioritize using RICE, align with engineering on effort, and write a detailed PRD. We run two-week sprints and I am in standups daily. Post-launch I track metrics in Mixpanel and iterate.',
      },
    ],
    scheduledAt: '2026-09-17T14:30:00',
  },
  {
    id: 'call3',
    candidateId: 'c7',
    jobId: 'j2',
    status: 'Scheduled',
    durationSeconds: null,
    score: null,
    summary: '',
    transcript: [],
    scheduledAt: '2026-09-22T11:00:00',
  },
];
