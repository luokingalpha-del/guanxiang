export default function TarotCardBack({ position, className = "" }: {
  position?: string;
  className?: string;
}) {
  return (
    <div className={`relative isolate aspect-[2/3] w-[132px] max-w-full overflow-hidden
                     border border-accent/60 bg-paper text-ink
                     shadow-[0_22px_44px_-32px_rgba(0,0,0,.9)] ${className}`}>
      <span aria-hidden="true" className="absolute inset-0 bg-[url('/patterns/grammar-ornament.jpg')]
                                         bg-cover bg-center opacity-20" />
      <span aria-hidden="true" className="absolute inset-x-0 bottom-0 h-2/5 bg-gradient-to-t
                                         from-paper via-paper/90 to-transparent" />
      <span aria-hidden="true" className="pointer-events-none absolute inset-[6px] border border-accent/30" />
      <svg aria-hidden="true" viewBox="0 0 64 64" stroke="currentColor"
           className="absolute inset-0 m-auto h-auto w-12 max-w-[55%] text-accent">
        <circle cx="32.00" cy="32.00" r="29.00" fill="none" className="opacity-60" />
        <polygon className="fill-accent/10" strokeLinejoin="round"
                 points="32.00,8.00 36.21,21.84 46.14,17.86 42.16,27.79
                         56.00,32.00 42.16,36.21 46.14,46.14 36.21,42.16
                         32.00,56.00 27.79,42.16 17.86,46.14 21.84,36.21
                         8.00,32.00 21.84,27.79 17.86,17.86 27.79,21.84" />
      </svg>
      {position && (
        <span className="absolute inset-x-3 bottom-3 break-words text-center text-[11px]
                         leading-snug tracking-[0.16em] text-ink/80">
          {position}
        </span>
      )}
    </div>
  );
}
