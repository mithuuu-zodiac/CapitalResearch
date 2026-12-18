interface BrandLogoProps {
  compact?: boolean;
}

export function BrandLogo({ compact = false }: BrandLogoProps) {
  return (
    <div className="brand-lockup">
      <svg
        width="36"
        height="36"
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="brand-crest"
        aria-hidden="true"
      >
        <rect
          x="1"
          y="1"
          width="34"
          height="34"
          rx="8"
          fill="var(--color-paper-3)"
          stroke="var(--color-rule-2)"
          strokeWidth="1.25"
        />
        {/* Architectural institutional pillars + ascending alpha line */}
        <rect x="8.5" y="19" width="3.5" height="9.5" rx="1" fill="var(--color-cool)" />
        <rect x="16.25" y="14.5" width="3.5" height="14" rx="1" fill="var(--color-ink-2)" />
        <rect x="24" y="10" width="3.5" height="18.5" rx="1" fill="var(--color-accent)" />
        <path
          d="M8.5 14L17.5 10L26.5 6.5"
          stroke="var(--color-accent)"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
        <circle cx="26.5" cy="6.5" r="2" fill="var(--color-accent)" />
      </svg>
      <div className="brand-copy">
        <div className="brand-wordmark">Banking &amp; Investment Analytics</div>
        {!compact && <div className="brand-tagline">Quantitative Equity &amp; Risk Research</div>}
      </div>
    </div>
  );
}
