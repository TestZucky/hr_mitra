import { Link } from 'react-router';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';

/** Where an HR at a free plan limit goes for more: the contact form, on billing.
 * There is no way to pay in the app yet. */
export function PaidPlanLink({
  children = 'Ask us about a paid plan',
  className,
}: {
  children?: string;
  className?: string;
}) {
  return (
    <Link
      to={`${paths.contact}?topic=BILLING`}
      className={cn('font-medium text-primary underline', className)}
    >
      {children}
    </Link>
  );
}
