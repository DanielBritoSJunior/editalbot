import type { NextConfig } from "next";

// Endereço da API (FastAPI). O navegador nunca chama esse endereço direto:
// ele chama /api/... na própria porta do front, e o Next.js repassa para cá.
const API_INTERNA = process.env.API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // O proxy corta a conexão em 30s por padrão. Indexar um edital grande
    // ou uma resposta longa do agente pode demorar mais: damos 10 minutos.
    proxyTimeout: 10 * 60 * 1000,
  },
  // Não comprimir as respostas: compressão segura o streaming (SSE) até juntar dados
  compress: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Proxy: /api/editais -> http://127.0.0.1:8000/editais
  // Assim front e API ficam na mesma origem (sem CORS e sem bloqueio entre portas)
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_INTERNA}/:path*` }];
  },
};

export default nextConfig;
