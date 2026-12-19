interface BrandLogoProps { compact?: boolean; }
export function BrandLogo({ compact = false }: BrandLogoProps) {
  return (
    <div className="brand-lockup">
      <svg width="38" height="38" viewBox="0 0 38 38" fill="none" className="brand-crest" aria-hidden="true">
        <rect x="1" y="1" width="36" height="36" rx="10" fill="var(--color-paper-2)" stroke="var(--color-rule-2)" />
        <path d="M8 27V19L14 15V27M17 27V12L23 8V27M26 27V6L31 3V27" stroke="var(--color-accent)" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M7 31H32" stroke="var(--color-ink-2)" strokeWidth="1.4" strokeLinecap="round" />
      </svg>
      <div className="brand-copy">
        <div className="brand-wordmark">Capital<span className="brand-wordmark-accent">Research</span></div>
        {!compact && <div className="brand-tagline">BANKING · MARKETS · QUANTITATIVE INTELLIGENCE</div>}
      </div>
    </div>
  );
}