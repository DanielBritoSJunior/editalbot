// Comunicação com a API do EditalBot (FastAPI)

// O front chama /api/... na própria porta; o next.config.ts repassa para a API (FastAPI).
export const API_URL = "/api";

// Tempo máximo esperando respostas rápidas (lista de editais)
const TIMEOUT_MS = 10_000;

export type EventoAgente =
  | { tipo: "ferramenta"; nome: string; args: Record<string, unknown> }
  | { tipo: "fontes"; fontes: number[] }
  | { tipo: "token"; texto: string }
  | { tipo: "fim"; conversa_id: string }
  | { tipo: "erro"; mensagem: string };

export type InfoUpload = { edital_id: string; paginas: number; pedacos: number };

async function lerErro(resposta: Response): Promise<string> {
  // 500 sem JSON = o proxy do Next não conseguiu falar com a API (back-end desligado)
  if (resposta.status === 500 && !resposta.headers.get("content-type")?.includes("json")) {
    return "A API não respondeu. O back-end está rodando?";
  }
  try {
    const corpo = await resposta.json();
    return typeof corpo.detail === "string" ? corpo.detail : JSON.stringify(corpo.detail);
  } catch {
    return `Erro ${resposta.status}`;
  }
}

export async function listarEditais(): Promise<string[]> {
  const resposta = await fetch(`${API_URL}/editais`, { signal: AbortSignal.timeout(TIMEOUT_MS) });
  if (!resposta.ok) throw new Error(await lerErro(resposta));
  return resposta.json();
}

export async function enviarEdital(arquivo: File): Promise<InfoUpload> {
  const form = new FormData();
  form.append("arquivo", arquivo);
  const resposta = await fetch(`${API_URL}/upload`, { method: "POST", body: form });
  if (!resposta.ok) throw new Error(await lerErro(resposta));
  return resposta.json();
}

export function urlPdf(editalId: string, pagina?: number): string {
  const base = `${API_URL}/editais/${encodeURIComponent(editalId)}/pdf`;
  return pagina ? `${base}#page=${pagina}` : base;
}

/**
 * Chama POST /agente e entrega cada evento do streaming (SSE) para `aoReceber`.
 *
 * Não dá para usar o EventSource nativo do navegador, porque ele só faz GET.
 * Por isso lemos o corpo da resposta "na mão", pedaço por pedaço.
 */
export async function conversarComAgente(
  corpo: { edital_id: string; pergunta: string; conversa_id: string | null },
  aoReceber: (evento: EventoAgente) => void,
  sinal?: AbortSignal,
): Promise<void> {
  const resposta = await fetch(`${API_URL}/agente`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
    signal: sinal,
  });
  if (!resposta.ok || !resposta.body) throw new Error(await lerErro(resposta));

  const leitor = resposta.body.getReader();
  const decodificador = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await leitor.read();
    if (done) break;
    buffer += decodificador.decode(value, { stream: true });

    // Cada evento SSE termina com uma linha em branco ("\n\n")
    const blocos = buffer.split("\n\n");
    buffer = blocos.pop() ?? ""; // o último pode estar incompleto: guarda para depois

    for (const bloco of blocos) {
      for (const linha of bloco.split("\n")) {
        if (linha.startsWith("data: ")) {
          aoReceber(JSON.parse(linha.slice(6)) as EventoAgente);
        }
      }
    }
  }
}
