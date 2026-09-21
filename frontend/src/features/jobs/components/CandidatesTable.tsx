import { Eye, Users } from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { EmptyState } from '@/components/ui/EmptyState';
import { ScorePill } from '@/components/ui/ScorePill';
import { Table, TableCell, TableMessageRow, TableRow } from '@/components/ui/Table';
import { paths } from '@/routes/paths';
import type { Candidate } from '@/types';

const HEADERS = [
  'Name',
  'Experience',
  'Location',
  'Notice period',
  'Screening',
  'Score',
  'Actions',
];

interface CandidatesTableProps {
  jobId: string;
  candidates: Candidate[];
}

export function CandidatesTable({ jobId, candidates }: CandidatesTableProps) {
  const navigate = useNavigate();

  return (
    <Table headers={HEADERS}>
      {candidates.length === 0 && (
        <TableMessageRow colSpan={HEADERS.length}>
          <EmptyState
            icon={Users}
            title="No candidates yet"
            subtitle="Upload CVs above to start screening candidates for this role."
          />
        </TableMessageRow>
      )}
      {candidates.map((candidate) => {
        const detailPath = paths.candidateDetail(jobId, candidate.id);
        return (
          <TableRow key={candidate.id} onActivate={() => navigate(detailPath)}>
            <TableCell>
              <div className="flex items-center gap-2">
                <Avatar name={candidate.name} />
                <div>
                  <div className="font-medium">{candidate.name}</div>
                  <div className="text-[12px] text-ink-muted">
                    {candidate.currentRole} · {candidate.currentCompany}
                  </div>
                </div>
              </div>
            </TableCell>
            <TableCell label="Experience" className="text-ink-muted">
              {candidate.experienceYears} yrs
            </TableCell>
            <TableCell label="Location" className="text-ink-muted">
              {candidate.location}
            </TableCell>
            <TableCell label="Notice period" className="text-ink-muted">
              {candidate.noticePeriod}
            </TableCell>
            <TableCell label="Screening">
              <Badge status={candidate.screeningStatus} />
            </TableCell>
            <TableCell label="Score">
              <ScorePill score={candidate.score} />
            </TableCell>
            <TableCell className="text-right max-md:pt-2">
              <Link
                to={detailPath}
                onClick={(event) => event.stopPropagation()}
                className={buttonStyles({
                  variant: 'ghost',
                  size: 'sm',
                  className: 'max-md:w-full max-md:justify-center',
                })}
              >
                <Eye size={13} strokeWidth={1.75} /> View
              </Link>
            </TableCell>
          </TableRow>
        );
      })}
    </Table>
  );
}
