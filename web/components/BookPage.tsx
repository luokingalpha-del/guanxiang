import Link from "next/link";
import type { ReactNode } from "react";
import { PageFooter, PageFrame, PageHeader } from "@/components/PageFrame";

export type BookLink = { id: string; title: string };

const references = [
  { href: "/knowledge", title: "知识库" },
  { href: "/capability", title: "能力地图" },
  { href: "/transits", title: "行运" },
];

export function BookPage({ title, route, tools, print = false, children }: {
  title: string;
  route?: string;
  tools?: ReactNode;
  print?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={`p5-book${print ? " p5-book--report" : ""}`} data-book-page>
      <PageFrame spine="观象">
        <PageHeader>
          {route ? (
            <nav className="p5-book-nav" aria-label="查证工具">
              {references.map(({ href, title: label }) => (
                <a key={href} href={href} aria-current={href === route ? "page" : undefined}>{label}</a>
              ))}
            </nav>
          ) : (
            <div className="p5-book-nav">
              <span>{title}</span>
              {tools}
            </div>
          )}
        </PageHeader>
        <main className="page-shell p5-book-main page-settle page-settle--doc">{children}</main>
        <PageFooter><Link href="/" className="p5-book-home text-note">回到入口</Link></PageFooter>
      </PageFrame>
    </div>
  );
}

export function BookColumns({ contents, children }: { contents: readonly BookLink[]; children: ReactNode }) {
  return (
    <div className="p5-book-columns">
      {contents.length > 0 && (
        <aside className="p5-book-aside">
          <div className="p5-book-contents-desktop">
            <p className="p5-book-contents-heading">目录</p>
            <Contents links={contents} />
          </div>
          <details className="p5-book-contents-mobile" data-book-contents-mobile>
            <summary className="p5-book-contents-heading">目录</summary>
            <Contents links={contents} />
          </details>
        </aside>
      )}
      <div className="p5-book-content">{children}</div>
    </div>
  );
}

function Contents({ links }: { links: readonly BookLink[] }) {
  return (
    <nav aria-label="目录" data-book-contents>
      <ol>
        {links.map(({ id, title }) => <li key={id}><a href={`#${id}`}>{title}</a></li>)}
      </ol>
    </nav>
  );
}
