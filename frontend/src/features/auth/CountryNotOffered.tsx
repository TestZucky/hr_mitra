import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { useAuth } from './useAuth';

/**
 * What an HR in a country the app does not work in yet sees instead of it
 * (2026-10-11). They could sign up, so we know where interest comes from;
 * we reach out by the address they confirmed once their country is offered.
 */
export function CountryNotOffered({ country, email }: { country: string; email: string }) {
  const { logout } = useAuth();
  const name = new Intl.DisplayNames(['en'], { type: 'region' }).of(country) ?? country;

  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-[400px]">
        <div className="mb-8 flex justify-center">
          <BrandMark size="lg" />
        </div>
        <Card className="p-7 sm:p-9">
          <h1 className="text-[19px] font-semibold tracking-[-0.3px] text-ink">
            HR Mitra is not available in {name} yet
          </h1>
          <p className="mt-3 mb-7 text-[13px] leading-[1.6] text-ink-muted">
            Thanks for signing up. We will reach out to you at{' '}
            <span className="font-medium text-ink">{email}</span> as soon as it is.
          </p>
          <Button variant="ghost" onClick={() => void logout()}>
            Sign out
          </Button>
        </Card>
      </div>
    </div>
  );
}
