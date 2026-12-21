interface BrandLogoProps { compact?: boolean; }

export function BrandLogo() {
  return (
    <div className="brand-lockup" aria-label="CapitalResearch">
      <img
        className="brand-image"
        src="/capitalresearch-logo.svg"
        alt="CapitalResearch — Financial Intelligence & Analytics"
        width="220"
        height="60"
      />
    </div>
  );
}
