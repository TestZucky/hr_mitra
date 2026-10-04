import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { paths } from '@/routes/paths';
import { LegalLayout } from './LegalLayout';

/**
 * Any address that is not a page. It used to send everybody to the overview,
 * which a search engine reads as every mistyped URL being a real page with the
 * same content. nginx answers these with a 404 and the HTML the build renders
 * from this component, and the router shows the same thing after a click.
 */
export function NotFoundPage() {
  return (
    <LegalLayout
      title="Page not found"
      intro="There is no page at this address. It may have moved, or the link may be mistyped."
    >
      <Link to={paths.landing} className={buttonStyles()}>
        Go to the home page
      </Link>
    </LegalLayout>
  );
}
