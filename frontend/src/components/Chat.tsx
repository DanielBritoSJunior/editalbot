"use client";

import { useEffect, useRef, useState } from "react";
import { conversarComAgente, type EventoAgente } from "@/lib/api";
import { Markdown } from "./Markdown";

type Passo = { nome: string; args: Record<string, unknown> };

type Mensagem =
  | { papel: "usuario"; texto: string }
  | {
      papel: "bot";
      texto: string;
      passos: Passo[];
      fontes: number[];
      status: "pensando" | "escrevendo" | "pronto" | "erro";
    };

// AAAA-MM-DD -> DD/MM/AAAA (as ferramentas recebem datas no formato ISO)
function dataBr(valor: unknown): string {
  const texto = String(valor ?? "");
  const m = texto.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  return m ? `${m[3]}/${m[2]}/${m[1]}` : texto;
}

const FERRAMENTAS: Record<string, { icone: string; rotulo: (a: Record<string, unknown>) => string }> = {
  buscar_no_edital: { icone: "🔍", rotulo: (a) => `Buscando no edital: “${a.consulta}”` },
  info_do_edital: { icone: "📄", rotulo: () => "Consultando os dados do arquivo do edital" },
  dias_entre_datas: {
    icone: "📅",
    rotulo: (a) =>
      `Calculando dias ${a.data_inicio ? `de ${dataBr(a.data_inicio)} ` : ""}até ${dataBr(a.data_prova)}`,
  },
  gerar_cronograma: {
    icone: "🗓️",
    rotulo: (a) => {
      const n = Array.isArray(a.disciplinas) ? a.disciplinas.length : 0;
      return `Montando o cronograma${n ? ` (${n} disciplinas, peso por nº de questões)` : ""}`;
    },
  },
};

const SUGESTOES = [
  "Quando é a prova?",
  "Qual o valor da taxa de inscrição?",
  "Quais disciplinas são cobradas e quantas questões cada uma tem?",
  "Monta um cronograma de estudos com 2h por dia",
];

export function Chat({ editalId }: { editalId: string }) {
  const [mensagens, setMensagens] = useState<Mensagem[]>([]);
  const [entrada, setEntrada] = useState("");
  const [conversaId, setConversaId] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const controle = useRef<AbortController | null>(null);
  const fim = useRef<HTMLDivElement>(null);

  // Rola até a última mensagem sempre que algo muda
  useEffect(() => {
    fim.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [mensagens]);

  // Atualiza só a última mensagem (a do bot que está sendo gerada)
  function atualizarBot(mudar: (m: Extract<Mensagem, { papel: "bot" }>) => Partial<Extract<Mensagem, { papel: "bot" }>>) {
    setMensagens((lista) => {
      const ultima = lista[lista.length - 1];
      if (!ultima || ultima.papel !== "bot") return lista;
      return [...lista.slice(0, -1), { ...ultima, ...mudar(ultima) }];
    });
  }

  function tratarEvento(ev: EventoAgente) {
    switch (ev.tipo) {
      case "ferramenta":
        atualizarBot((m) => ({ passos: [...m.passos, { nome: ev.nome, args: ev.args }] }));
        break;
      case "fontes":
        atualizarBot(() => ({ fontes: ev.fontes }));
        break;
      case "token":
        atualizarBot((m) => ({ texto: m.texto + ev.texto, status: "escrevendo" }));
        break;
      case "fim":
        setConversaId(ev.conversa_id); // guarda para o agente lembrar da conversa
        atualizarBot(() => ({ status: "pronto" }));
        break;
      case "erro":
        atualizarBot((m) => ({
          status: "erro",
          texto: m.texto + `\n\n**Erro:** ${ev.mensagem}`,
        }));
        break;
    }
  }

  async function perguntar(texto: string) {
    const pergunta = texto.trim();
    if (!pergunta || ocupado) return;

    setEntrada("");
    setOcupado(true);
    setMensagens((lista) => [
      ...lista,
      { papel: "usuario", texto: pergunta },
      { papel: "bot", texto: "", passos: [], fontes: [], status: "pensando" },
    ]);

    controle.current = new AbortController();
    try {
      await conversarComAgente(
        { edital_id: editalId, pergunta, conversa_id: conversaId },
        tratarEvento,
        controle.current.signal,
      );
      atualizarBot((m) => (m.status === "erro" ? {} : { status: "pronto" }));
    } catch (e) {
      const cancelado = e instanceof DOMException && e.name === "AbortError";
      // TypeError = a requisição nem chegou ao servidor (rede / API desligada).
      // Outros erros vêm da própria API (ex.: limite do demo) e já têm mensagem clara.
      const semConexao = e instanceof TypeError;
      atualizarBot((m) => ({
        status: cancelado ? "pronto" : "erro",
        texto: cancelado
          ? m.texto + (m.texto ? "\n\n" : "") + "_Resposta interrompida._"
          : semConexao
            ? "**Não consegui falar com a API.** Confira se o back-end está rodando (`uvicorn app.main:app --reload`)."
            : `⚠️ ${e instanceof Error ? e.message : "Algo deu errado."}`,
      }));
    } finally {
      setOcupado(false);
      controle.current = null;
    }
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <header className="flex items-center justify-between border-b border-zinc-200 px-6 py-3 dark:border-zinc-800">
        <div className="min-w-0">
          <p className="text-xs text-zinc-500">Conversando com</p>
          <h2 className="truncate font-medium">{editalId}</h2>
        </div>
        {mensagens.length > 0 && (
          <button
            onClick={() => {
              controle.current?.abort();
              setMensagens([]);
              setConversaId(null);
            }}
            className="rounded-lg border border-zinc-200 px-3 py-1.5 text-sm hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
          >
            Nova conversa
          </button>
        )}
      </header>

      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-6 px-6 py-8">
          {mensagens.length === 0 ? (
            <div className="py-10 text-center">
              <p className="text-2xl font-semibold tracking-tight">O que você quer saber?</p>
              <p className="mt-2 text-sm text-zinc-500">
                As respostas citam a página do edital. Clique na citação para abrir o PDF.
              </p>
              <div className="mt-8 grid gap-2 sm:grid-cols-2">
                {SUGESTOES.map((s) => (
                  <button
                    key={s}
                    onClick={() => perguntar(s)}
                    className="rounded-xl border border-zinc-200 p-3 text-left text-sm text-zinc-700 transition-colors hover:border-amber-400 hover:bg-amber-50 dark:border-zinc-800 dark:text-zinc-300 dark:hover:bg-amber-500/10"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            mensagens.map((m, i) =>
              m.papel === "usuario" ? (
                <div key={i} className="flex justify-end">
                  <p className="max-w-[85%] rounded-2xl rounded-br-md bg-zinc-900 px-4 py-2.5 text-sm whitespace-pre-wrap text-white dark:bg-zinc-100 dark:text-zinc-900">
                    {m.texto}
                  </p>
                </div>
              ) : (
                <div key={i} className="flex flex-col gap-3">
                  {/* Passos do agente: as ferramentas que ele decidiu usar */}
                  {m.passos.length > 0 && (
                    <ul className="flex flex-col gap-1 border-l-2 border-zinc-200 pl-3 dark:border-zinc-700">
                      {m.passos.map((p, j) => {
                        const f = FERRAMENTAS[p.nome];
                        return (
                          <li key={j} className="text-xs text-zinc-500">
                            {f ? `${f.icone} ${f.rotulo(p.args)}` : `🔧 ${p.nome}`}
                          </li>
                        );
                      })}
                    </ul>
                  )}

                  {m.status === "pensando" && !m.texto && (
                    <p className="flex items-center gap-2 text-sm text-zinc-500">
                      <span className="flex gap-1">
                        <span className="size-1.5 animate-bounce rounded-full bg-zinc-400 [animation-delay:-0.3s]" />
                        <span className="size-1.5 animate-bounce rounded-full bg-zinc-400 [animation-delay:-0.15s]" />
                        <span className="size-1.5 animate-bounce rounded-full bg-zinc-400" />
                      </span>
                      Pensando…
                    </p>
                  )}

                  {m.texto && <Markdown texto={m.texto} editalId={editalId} />}

                  {m.status === "pronto" && m.fontes.length > 0 && (
                    <p className="text-xs text-zinc-500">📑 Páginas consultadas: {m.fontes.join(", ")}</p>
                  )}
                </div>
              ),
            )
          )}
          <div ref={fim} />
        </div>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          perguntar(entrada);
        }}
        className="border-t border-zinc-200 p-4 dark:border-zinc-800"
      >
        <div className="mx-auto flex max-w-3xl items-end gap-2 rounded-2xl border border-zinc-300 bg-white p-2 focus-within:border-amber-400 dark:border-zinc-700 dark:bg-zinc-900">
          <textarea
            value={entrada}
            onChange={(e) => setEntrada(e.target.value)}
            onKeyDown={(e) => {
              // Enter envia; Shift+Enter pula linha
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                perguntar(entrada);
              }
            }}
            rows={1}
            placeholder="Pergunte algo sobre o edital…"
            className="max-h-40 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none [field-sizing:content]"
          />
          {ocupado ? (
            <button
              type="button"
              onClick={() => controle.current?.abort()}
              className="rounded-xl bg-zinc-200 px-4 py-2 text-sm font-medium hover:bg-zinc-300 dark:bg-zinc-700 dark:hover:bg-zinc-600"
            >
              Parar
            </button>
          ) : (
            <button
              type="submit"
              disabled={!entrada.trim()}
              className="rounded-xl bg-amber-400 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-amber-300 disabled:opacity-40"
            >
              Enviar
            </button>
          )}
        </div>
      </form>
    </section>
  );
}
