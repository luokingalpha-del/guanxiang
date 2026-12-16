import Link from "next/link";
import type { ReactNode } from "react";
import PaperWatermark, { PaperEdgeMark } from "@/components/PaperWatermark";

export type PaperMotif = "bazi" | "gua";

export function PageFrame({ spine, motif, motifContext = "entry", children }: {
  spine: string;
  motif?: PaperMotif;
  motifContext?: "entry" | "reading";
  children: ReactNode;
}) {
  return (
    <div className="page-frame" data-paper-motif={motif} data-paper-context={motif ? motifContext : undefined}>
      <div className="page-frame__rules" aria-hidden="true">
        <i className="page-frame__corner" />
        <i className="page-frame__corner" />
        <i className="page-frame__corner" />
        <i className="page-frame__corner" />
      </div>
      {motif && (
        <div className="paper-watermark" aria-hidden="true">
          <div className="paper-watermark__crop">
            <PaperWatermark kind={motif} />
          </div>
          <PaperEdgeMark kind={motif} />
        </div>
      )}
      <span aria-hidden="true" className="page-frame__spine text-note">{spine}</span>
      {children}
    </div>
  );
}

export function Seal({ children, outline = false, decorative = false }: {
  children: ReactNode;
  outline?: boolean;
  decorative?: boolean;
}) {
  return (
    <span aria-hidden={decorative || undefined} className={outline ? "page-seal page-seal--outline" : "page-seal"}>
      {children}
    </span>
  );
}

export function PageHeader({ children }: { children?: ReactNode }) {
  return (
    <header className="page-shell page-masthead">
      <Link href="/" aria-label="观象首页"><Seal>观</Seal></Link>
      {children}
    </header>
  );
}

export function PageFooter({ children }: { children: ReactNode }) {
  return <footer className="page-shell page-foot">{children}</footer>;
}

export function Plate({ title, number, caption, children }: {
  title: string;
  number?: string;
  caption?: ReactNode;
  children: ReactNode;
}) {
  return (
    <figure className="atlas-plate">
      <div className="atlas-plate__header">
        <h2 className="font-serif text-section">{title}</h2>
        {number && <span className="atlas-plate__number text-note">图版 {number}</span>}
      </div>
      {children}
      {caption && <figcaption className="atlas-plate__caption text-note">{caption}</figcaption>}
    </figure>
  );
}
