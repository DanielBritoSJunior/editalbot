"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { urlPdf } from "@/lib/api";

/**
 * Transforma as citações "[p. 7]" ou "[p. 7, 13]" em links de Markdown
 * que abrem o PDF direto na página citada.
 */
function linkarCitacoes(texto: string, editalId: string): string {
  return texto.replace(/\[p\.\s*([\d,\se]+)\]/g, (_, numeros: string) =>
    numeros
      .split(/,|\be\b/)
      .map((n) => n.trim())
      .filter(Boolean)
      .map((n) => `[p. ${n}](${urlPdf(editalId, Number(n))})`)
      .join(" "),
  );
}

export function Markdown({ texto, editalId }: { texto: string; editalId: string }) {
  return (
    <div className="prose prose-zinc prose-sm max-w-none dark:prose-invert prose-headings:font-semibold prose-table:text-sm prose-th:bg-zinc-100 dark:prose-th:bg-zinc-800 prose-th:px-3 prose-td:px-3">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            const ehCitacao = href?.includes("/pdf#page=");
            return (
              <a
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className={
                  ehCitacao
                    ? "mx-0.5 inline-flex items-center rounded-md bg-amber-100 px-1.5 py-0.5 text-xs font-medium text-amber-900 no-underline hover:bg-amber-200 dark:bg-amber-500/20 dark:text-amber-200 dark:hover:bg-amber-500/30"
                    : undefined
                }
              >
                {children}
              </a>
            );
          },
          table: ({ children }) => (
            <div className="overflow-x-auto">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {linkarCitacoes(texto, editalId)}
      </ReactMarkdown>
    </div>
  );
}
