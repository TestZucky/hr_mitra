import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';

// From the root, not bare fragments, so they also work from the privacy,
// terms and contact pages, which share this header.
const NAV_LINKS = [
  { label: 'How It Works', href: '/#how-it-works' },
  { label: 'Pricing', href: '/#pricing' },
  { label: 'Why HR Mitra', href: '/#difference' },
  { label: 'FAQ', href: '/#faq' },
];

/**
 * Sticky, and invisible until the page moves. The hero is pulled up behind it
 * and paints its own backdrop there, so an unscrolled header with a surface of
 * its own would draw a white bar across the top of a tinted screen. Once the
 * page has moved it is covering content, and the surface, border and shadow
 * arrive together to say so.
 *
 * The section links appear at `lg`, not `md`. At tablet width they fit only by
 * wrapping onto a second line, which breaks the bar, and they are reachable by
 * scrolling the page they point into anyway.
 */
export function LandingHeader() {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  return (
    <header
      className={cn(
        'sticky top-0 z-50 transition-[background-color,border-color,box-shadow] duration-200',
        scrolled
          ? 'border-b border-line bg-surface/95 shadow-[0_1px_12px_rgba(0,0,0,0.06)] backdrop-blur-md'
          : 'border-b border-transparent bg-transparent',
      )}
    >
      <div className="mx-auto flex h-15 max-w-[1100px] items-center gap-2 px-5 md:px-8">
        <Link to={paths.landing} className="shrink-0 lg:mr-9">
          <BrandMark />
        </Link>

        <nav className="hidden flex-1 gap-0.5 lg:flex">
          {NAV_LINKS.map((link) => (
            <a
              key={link.label}
              href={link.href}
              className="rounded-md px-3 py-1.5 text-[14px] whitespace-nowrap text-ink-muted transition-colors hover:bg-surface-hover hover:text-ink-strong"
            >
              {link.label}
            </a>
          ))}
        </nav>

        <div className="flex flex-1 items-center justify-end gap-2 lg:flex-none">
          <Link
            to={paths.login}
            className={buttonStyles({ variant: 'ghost', className: 'text-ink-strong' })}
          >
            Login
          </Link>
          {/* Hidden on the smallest screens, where the hero's own call to
              action is a scroll away and two buttons crowd the bar. */}
          <Link to={paths.signup} className={cn(buttonStyles(), 'hidden sm:inline-flex')}>
            Start Free
          </Link>
        </div>
      </div>
    </header>
  );
}
