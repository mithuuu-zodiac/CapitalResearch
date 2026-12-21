interface BrandLogoProps {
  compact?: boolean;
}

export function BrandLogo({ compact = false }: BrandLogoProps) {
  return (
    <div className={`brand-lockup ${compact ? "brand-lockup--compact" : ""}`} aria-label="CapitalResearch">
      <img
        className="brand-image"
        src="./capitalresearch-logo.svg"
        alt="CapitalResearch — Financial Intelligence & Analytics"
        width={compact ? 210 : 260}
        height={compact ? 58 : 71}
      />
    </div>
  );
}
