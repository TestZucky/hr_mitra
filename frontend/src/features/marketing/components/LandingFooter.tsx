const LINKS = ['Privacy', 'Terms', 'Contact'];

export function LandingFooter() {
  return (
    <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line-dark bg-surface-dark px-5 py-6 md:px-8">
      <div className="flex items-center gap-2">
        <div className="flex size-6 items-center justify-center rounded-[5px] bg-primary text-[11px] font-bold text-white">
          H
        </div>
        <span className="text-[13px] font-medium text-ink-muted">HR Mitra</span>
      </div>

      <nav className="flex gap-6">
        {LINKS.map((label) => (
          /* Not yet pages of their own; the anchors keep the shape of the
             footer honest until they are. Colours are a step brighter than the
             design, which is unreadable on this background. */
          <a
            key={label}
            href="#"
            className="text-[12px] text-ink-muted transition-colors hover:text-white"
          >
            {label}
          </a>
        ))}
      </nav>

      <p className="text-[12px] text-ink-muted">© 2026 HR Mitra · Built for Indian HR teams</p>
    </footer>
  );
}
