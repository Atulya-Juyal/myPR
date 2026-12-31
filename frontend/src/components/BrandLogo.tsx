export function BrandLogo({ size = "md" }: { size?: "sm" | "md" | "lg" }) {
  const s = size === "sm" ? 20 : size === "lg" ? 32 : 24;
  return (
    <svg
      width={s}
      height={s}
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect
        x="0.75"
        y="0.75"
        width="30.5"
        height="30.5"
        rx="2"
        strokeWidth="1.5"
        className="fill-[#14181b] stroke-[#14181b] dark:fill-[#111519] dark:stroke-[#677685]"
      />
      <rect x="6" y="6" width="5" height="5" className="fill-[#f7f8f6] dark:fill-[#e8ecef]" />
      <rect x="7.5" y="11" width="2" height="10" className="fill-[#f7f8f6] dark:fill-[#e8ecef]" />
      <rect x="6" y="21" width="5" height="5" className="fill-[#f7f8f6] dark:fill-[#e8ecef]" />
      <rect x="14" y="6.5" width="12" height="4" className="fill-[#ea666b]" />
      <rect x="14" y="14" width="12" height="4" className="fill-[#4fc494]" />
      <rect x="17" y="22.5" width="6" height="2" className="fill-[#73a8e0]" />
      <rect x="19" y="20.5" width="2" height="6" className="fill-[#73a8e0]" />
    </svg>
  );
}
