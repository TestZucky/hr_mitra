import { Download, FileText } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';

/** Resume preview placeholder until documents are served by the backend. */
export function ResumeCard({ candidateName }: { candidateName: string }) {
  return (
    <Card className="overflow-hidden">
      <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
        <h2 className="text-[13px] font-medium text-ink">Resume</h2>
        <Button variant="ghost" size="sm">
          <Download size={13} strokeWidth={1.75} /> Download PDF
        </Button>
      </div>
      <div className="flex min-h-[200px] items-center justify-center bg-surface-muted p-6 text-center">
        <div>
          <FileText size={28} strokeWidth={1.25} className="mx-auto mb-2 text-ink-faint" />
          <div className="text-[13px] text-ink-muted">{candidateName}_Resume.pdf</div>
          <div className="mt-0.5 text-[12px] text-ink-subtle">2 pages · uploaded via bulk CV</div>
        </div>
      </div>
    </Card>
  );
}
