# EditalBot: front-end

Interface de chat do EditalBot, em **Next.js + Tailwind**.

- Upload de edital com arrastar e soltar
- Chat com o agente em **streaming** (lê o SSE da rota `POST /agente`)
- Passos do agente visíveis ("🔍 Buscando no edital…")
- Respostas em Markdown (negrito, listas, tabelas)
- Citações `[p. N]` viram links que abrem o PDF na página citada
- Memória da conversa (reenvia o `conversa_id`)

## Rodando

Com a API rodando em `http://localhost:8000`:

```powershell
npm install
npm run dev
```

Abra http://localhost:3000.

O navegador chama `/api/...` na própria porta do front, e o Next.js repassa para a API (proxy configurado em `next.config.ts`). Assim front e API ficam na mesma origem, sem CORS. Para usar outra URL de API, copie `.env.example` para `.env.local` e ajuste `API_URL`.

## Estrutura

```
src/
├── app/
│   ├── layout.tsx       # HTML base, fonte, título
│   ├── page.tsx         # página principal: sidebar + chat
│   └── globals.css      # Tailwind + plugin de tipografia
├── components/
│   ├── Sidebar.tsx      # upload e lista de editais
│   ├── Chat.tsx         # conversa, streaming e passos do agente
│   └── Markdown.tsx     # renderiza a resposta e linka as citações
└── lib/
    └── api.ts           # chamadas à API e leitura do streaming SSE
```
