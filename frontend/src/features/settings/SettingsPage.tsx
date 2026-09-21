import { Card, CardHeader } from '@/components/ui/Card';
import { PageHeader } from '@/components/ui/PageHeader';

interface SettingsSection {
  title: string;
  fields: { label: string; value: string }[];
}

// Read-only placeholders until settings are backed by the API.
const SECTIONS: SettingsSection[] = [
  {
    title: 'Company',
    fields: [
      { label: 'Company name', value: 'Acme Technologies Pvt Ltd' },
      { label: 'Primary HR contact', value: 'Priya Nair' },
      { label: 'HR email', value: 'hr@acme.co.in' },
    ],
  },
  {
    title: 'AI Screening',
    fields: [
      { label: 'Screening model', value: 'HR Mitra Standard' },
      { label: 'Auto-reject threshold', value: 'Score below 30' },
      { label: 'Auto-pass threshold', value: 'Score above 80 (manual review still required)' },
    ],
  },
  {
    title: 'Notifications',
    fields: [
      { label: 'New CV screened', value: 'Email + in-app' },
      { label: 'Call completed', value: 'Email + in-app' },
    ],
  },
];

export function SettingsPage() {
  return (
    <div className="max-w-[640px] p-4 sm:p-6 lg:p-8">
      <PageHeader title="Settings" />

      {SECTIONS.map((section) => (
        <Card key={section.title} className="mb-4">
          <CardHeader>{section.title}</CardHeader>
          <dl className="py-2">
            {section.fields.map((field) => (
              <div
                key={field.label}
                className="flex items-center justify-between gap-4 border-t border-line-soft px-5 py-2.5 text-[13px] first:border-t-0"
              >
                <dt className="text-ink-muted">{field.label}</dt>
                <dd className="text-right font-medium text-ink">{field.value}</dd>
              </div>
            ))}
          </dl>
        </Card>
      ))}
    </div>
  );
}
