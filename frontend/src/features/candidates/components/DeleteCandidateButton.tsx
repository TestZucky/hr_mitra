import { Ban, Coins, FileX, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { ConfirmDialog } from '@/components/ui/ConfirmDialog';
import { ApiError } from '@/lib/api';
import { deleteApplication } from '../api';

interface DeleteCandidateButtonProps {
  applicationId: string;
  name: string;
  /** Where to go once they are gone: their page no longer exists. */
  backTo: string;
}

/**
 * Deletes this candidate from their opening, after a warning. Nothing about
 * them can be brought back, and the credits already spent on them stay spent,
 * so the dialog says both before anything happens.
 */
export function DeleteCandidateButton({ applicationId, name, backTo }: DeleteCandidateButtonProps) {
  const navigate = useNavigate();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const remove = () => {
    setBusy(true);
    setError(null);
    deleteApplication(applicationId)
      .then(() => navigate(backTo, { replace: true }))
      .catch((cause: unknown) => {
        setAsking(false);
        setBusy(false);
        setError(cause instanceof ApiError ? cause.message : 'Could not delete. Try again.');
      });
  };

  return (
    <div>
      <Button
        variant="ghost"
        onClick={() => setAsking(true)}
        className="text-reject hover:text-reject"
        aria-label={`Delete ${name}`}
      >
        <Trash2 size={13} strokeWidth={1.75} />
        {/* Icon only on a phone, where the header row has no room left. */}
        <span className="max-sm:hidden">Delete</span>
      </Button>
      {error !== null && (
        <p role="alert" className="mt-1.5 text-right text-[12px] text-reject">
          {error}
        </p>
      )}
      <ConfirmDialog
        open={asking}
        title={`Delete ${name}?`}
        lead="They are removed from this opening for good."
        points={[
          { icon: FileX, text: 'Their CV, screening and any call recording are deleted.' },
          { icon: Ban, text: 'This cannot be undone.' },
          { icon: Coins, text: 'Credits already used on them are not given back.' },
        ]}
        confirmLabel={busy ? 'Deleting…' : 'Delete candidate'}
        busy={busy}
        onConfirm={remove}
        onCancel={() => setAsking(false)}
      />
    </div>
  );
}
