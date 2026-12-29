export function BrandLogo({ size = "md" }: { size?: "sm" | "md" }) {
  const s = size === "sm" ? 18 : 22;
  return (
    <svg
      width={s}
      height={s}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className="shrink-0 text-ink"
    >
      <rect x="2.5" y="2.5" width="19" height="19" stroke="currentColor" strokeWidth="1.5" />
      <line x1="2.5" y1="9" x2="21.5" y2="9" stroke="currentColor" strokeWidth="1.2" />
      <line x1="9" y1="9" x2="9" y2="21.5" stroke="currentColor" strokeWidth="1.2" />
      <rect x="11.5" y="12" width="7" height="2" fill="var(--c-redline)" />
      <rect x="11.5" y="16" width="5" height="2" fill="var(--c-emerald)" />
    </svg>
  );
}
