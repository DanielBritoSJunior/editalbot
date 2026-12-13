/**
 * Cloudflare Pages Function: repassa /api/... para a API hospedada no Render.
 *
 * O front (páginas estáticas) fica no Cloudflare Pages, no seu domínio.
 * Tudo que começa com /api é enviado para o Render, que roda o FastAPI.
 * Para o navegador continua sendo um endereço só: sem CORS.
 *
 * Configure no Cloudflare Pages (Settings -> Variables and Secrets):
 *   API_ORIGEM = https://editalbot.onrender.com  (o endereço do seu serviço no Render)
 */
export async function onRequest({ request, env }) {
  if (!env.API_ORIGEM) {
    return new Response(
      JSON.stringify({ detail: "API_ORIGEM não configurada no Cloudflare Pages." }),
      { status: 500, headers: { "content-type": "application/json" } },
    );
  }

  const url = new URL(request.url);
  // Mantém o caminho: /api/editais -> https://...onrender.com/api/editais
  const destino = new URL(url.pathname + url.search, env.API_ORIGEM);

  const headers = new Headers(request.headers);
  headers.delete("host");
  // Passa o IP real do visitante: sem isso, todos chegariam com o IP do Cloudflare
  // e dividiriam o mesmo limite de perguntas do demo
  const ip = request.headers.get("cf-connecting-ip");
  if (ip) headers.set("x-forwarded-for", ip);

  const resposta = await fetch(destino, {
    method: request.method,
    headers,
    body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
    redirect: "manual",
  });

  // Devolve o corpo como stream: o streaming (SSE) do agente continua chegando aos poucos
  return new Response(resposta.body, {
    status: resposta.status,
    statusText: resposta.statusText,
    headers: resposta.headers,
  });
}
