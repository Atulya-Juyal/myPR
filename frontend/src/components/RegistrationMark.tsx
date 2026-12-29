export function RegistrationMark({
  className = "",
}: {
  className?: string;
}) {
  return (
    <svg
      width="13"
      height="13"
      viewBox="0 0 13 13"
      fill="none"
      aria-hidden="true"
      className={`pointer-events-none select-none text-border-strong ${className}`}
    >
      <line x1="6.5" y1="0" x2="6.5" y2="13" stroke="currentColor" strokeWidth="1" />
      <line x1="0" y1="6.5" x2="13" y2="6.5" stroke="currentColor" strokeWidth="1" />
    </svg>
  );
}
