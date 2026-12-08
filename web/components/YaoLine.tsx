type YaoLineProps = {
  yang: boolean;
  moving?: boolean;
  label?: string;
  className?: string;
};

export default function YaoLine({
  yang,
  moving = false,
  label,
  className = "",
}: YaoLineProps) {
  const stroke = `h-[8px] flex-1 rounded-[1px] ${moving ? "bg-seal" : "bg-ink/80"}`;

  return (
    <div className={`flex min-h-4 items-center gap-3 ${className}`}>
      {label !== undefined && (
        <span className={`w-9 shrink-0 text-right text-[11px] tracking-[0.06em] ${
          moving ? "text-seal" : "text-ink/60"
        }`}>
          {label}
        </span>
      )}
      <div role="img" aria-label={yang ? "阳爻" : "阴爻"}
           className="relative flex min-w-0 flex-1 gap-[12px]">
        {moving && (
          <div aria-hidden="true"
               className="pointer-events-none absolute -inset-x-1.5 -inset-y-1 rounded-full border border-seal/60" />
        )}
        <div className={stroke} />
        {!yang && <div className={stroke} />}
      </div>
      <span className="w-3 shrink-0 text-[10px] text-seal">{moving ? "动" : ""}</span>
    </div>
  );
}
