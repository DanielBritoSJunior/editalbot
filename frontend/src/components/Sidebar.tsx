"use client";

import { useEffect, useRef, useState } from "react";
import { enviarEdital, urlPdf, type InfoUpload } from "@/lib/api";

type Props = {
  editais: string[];
  selecionado: string | null;
  aoSelecionar: (id: string) => void;
  aoEnviar: (id: string) => void;
  erroApi: string | null;
};

// Estado do envio do edital, mostrado num cartão logo abaixo da área de upload
type StatusEnvio =
  | { tipo: "enviando"; arquivo: string }
  | { tipo: "ok"; arquivo: string; info: InfoUpload }
  | { tipo: "erro"; arquivo: string; mensagem: string };

function formatarTempo(segundos: number) {
  const m = Math.floor(segundos / 60);
  const s = segundos % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function Sidebar({ editais, selecionado, aoSelecionar, aoEnviar, erroApi }: Props) {
  const [status, setStatus] = useState<StatusEnvio | null>(null);
  const [segundos, setSegundos] = useState(0);
  const [arrastando, setArrastando] = useState(false);
  const [novo, setNovo] = useState<string | null>(null); // edital recém-enviado (ganha selo "novo")
  const input = useRef<HTMLInputElement>(null);
  const enviando = status?.tipo === "enviando";

  // Cronômetro enquanto indexa: mostra que não travou
  useEffect(() => {
    if (!enviando) return;
    const inicio = Date.now();
    const timer = setInterval(() => setSegundos(Math.floor((Date.now() - inicio) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [enviando]);

  async function enviar(arquivo: File | undefined) {
    if (!arquivo || enviando) return;
    if (!arquivo.name.toLowerCase().endsWith(".pdf")) {
      setStatus({ tipo: "erro", arquivo: arquivo.name, mensagem: "Envie um arquivo PDF." });
      return;
    }
    setSegundos(0);
    setStatus({ tipo: "enviando", arquivo: arquivo.name });
    try {
      const info = await enviarEdital(arquivo);
      setStatus({ tipo: "ok", arquivo: arquivo.name, info });
      setNovo(info.edital_id);
      aoEnviar(info.edital_id); // atualiza a lista e já seleciona o edital novo
    } catch (e) {
      setStatus({
        tipo: "erro",
        arquivo: arquivo.name,
        mensagem: e instanceof Error ? e.message : "Falha no envio.",
      });
    } finally {
      if (input.current) input.current.value = "";
    }
  }

  return (
    <aside className="flex w-full shrink-0 flex-col gap-6 border-b border-zinc-200 bg-zinc-50 p-5 md:h-dvh md:w-72 md:border-r md:border-b-0 dark:border-zinc-800 dark:bg-zinc-900">
      <div>
        <h1 className="flex items-center gap-2 text-lg font-semibold tracking-tight">
          <span className="grid size-8 place-items-center rounded-lg bg-amber-400 text-base text-zinc-900">
            📚
          </span>
          EditalBot
        </h1>
        <p className="mt-1 text-xs text-zinc-500">Converse com o edital do seu concurso.</p>
      </div>

      {/* Upload com arrastar e soltar */}
      {/* <label> envolvendo o input: clicar em qualquer lugar abre o seletor de arquivo
          de forma nativa, sem JavaScript (funciona em qualquer navegador) */}
      <label
        onDragOver={(e) => {
          e.preventDefault();
          setArrastando(true);
        }}
        onDragLeave={() => setArrastando(false)}
        onDrop={(e) => {
          e.preventDefault();
          setArrastando(false);
          enviar(e.dataTransfer.files[0]);
        }}
        className={`block cursor-pointer rounded-xl border-2 border-dashed p-4 text-center text-sm transition-colors focus-within:border-amber-400 ${
          arrastando
            ? "border-amber-400 bg-amber-50 dark:bg-amber-500/10"
            : "border-zinc-300 hover:border-zinc-400 dark:border-zinc-700 dark:hover:border-zinc-600"
        } ${enviando ? "pointer-events-none opacity-60" : ""}`}
      >
        <input
          ref={input}
          type="file"
          accept="application/pdf,.pdf"
          disabled={enviando}
          className="sr-only"
          onChange={(e) => enviar(e.target.files?.[0])}
        />
        <span className="font-medium">{enviando ? "Aguarde…" : "Enviar edital"}</span>
        <span className="block text-xs text-zinc-500">Arraste o PDF ou clique aqui</span>
      </label>

      {/* Cartão de status do envio */}
      {status && (
        <div
          role="status"
          aria-live="polite"
          className={`-mt-3 rounded-xl border p-3 text-sm ${
            status.tipo === "enviando"
              ? "border-amber-300 bg-amber-50 dark:border-amber-500/40 dark:bg-amber-500/10"
              : status.tipo === "ok"
                ? "border-emerald-300 bg-emerald-50 dark:border-emerald-500/40 dark:bg-emerald-500/10"
                : "border-red-300 bg-red-50 dark:border-red-500/40 dark:bg-red-500/10"
          }`}
        >
          <div className="flex items-start gap-2">
            {status.tipo === "enviando" ? (
              <span className="mt-0.5 size-4 shrink-0 animate-spin rounded-full border-2 border-amber-200 border-t-amber-500" />
            ) : (
              <span className="shrink-0">{status.tipo === "ok" ? "✅" : "⚠️"}</span>
            )}
            <div className="min-w-0 flex-1">
              <p className="font-medium">
                {status.tipo === "enviando"
                  ? "Lendo e indexando o edital…"
                  : status.tipo === "ok"
                    ? "Edital pronto!"
                    : "Não consegui enviar"}
              </p>
              <p className="truncate text-xs text-zinc-500" title={status.arquivo}>
                {status.arquivo}
              </p>

              {status.tipo === "enviando" && (
                <p className="mt-1.5 text-xs text-zinc-600 dark:text-zinc-400">
                  ⏱ {formatarTempo(segundos)}
                  {segundos >= 10 && " · editais grandes podem levar alguns minutos"}
                </p>
              )}
              {status.tipo === "ok" && (
                <p className="mt-1.5 text-xs text-zinc-600 dark:text-zinc-400">
                  {status.info.paginas} páginas · {status.info.pedacos} trechos indexados. Já está
                  selecionado: pode perguntar!
                </p>
              )}
              {status.tipo === "erro" && (
                <p className="mt-1.5 text-xs text-red-700 dark:text-red-300">{status.mensagem}</p>
              )}
            </div>
            {status.tipo !== "enviando" && (
              <button
                onClick={() => setStatus(null)}
                aria-label="Fechar aviso"
                className="-mt-1 -mr-1 rounded p-1 text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200"
              >
                ✕
              </button>
            )}
          </div>
        </div>
      )}

      {/* Lista de editais */}
      <nav className="flex min-h-0 flex-1 flex-col">
        <h2 className="mb-2 text-xs font-medium tracking-wide text-zinc-500 uppercase">Editais</h2>
        {erroApi ? (
          <p className="rounded-lg bg-red-50 p-3 text-xs text-red-700 dark:bg-red-500/10 dark:text-red-300">
            {erroApi}
          </p>
        ) : editais.length === 0 ? (
          <p className="text-xs text-zinc-500">Nenhum edital ainda. Envie o primeiro acima.</p>
        ) : (
          <ul className="-mx-2 flex flex-col gap-0.5 overflow-y-auto">
            {editais.map((id) => (
              <li key={id} className="group flex items-center">
                <button
                  onClick={() => aoSelecionar(id)}
                  className={`flex-1 truncate rounded-lg px-2 py-1.5 text-left text-sm transition-colors ${
                    id === selecionado
                      ? "bg-zinc-200 font-medium dark:bg-zinc-800"
                      : "text-zinc-600 hover:bg-zinc-100 dark:text-zinc-400 dark:hover:bg-zinc-800/60"
                  }`}
                >
                  {id}
                  {id === novo && (
                    <span className="ml-2 rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-medium text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300">
                      novo
                    </span>
                  )}
                </button>
                <a
                  href={urlPdf(id)}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Abrir PDF"
                  className="ml-1 rounded px-1.5 py-1 text-xs text-zinc-400 opacity-0 group-hover:opacity-100 hover:text-zinc-700 focus:opacity-100 dark:hover:text-zinc-200"
                >
                  PDF ↗
                </a>
              </li>
            ))}
          </ul>
        )}
      </nav>
    </aside>
  );
}
