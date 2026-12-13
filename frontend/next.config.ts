import type { NextConfig } from "next";

// Dois modos:
// - Desenvolvimento (npm run dev): o Next roda o front e repassa /api/... para o FastAPI.
// - Produção (npm run build:estatico): gera páginas estáticas na pasta out/,
//   que o próprio FastAPI serve. Front e API ficam num container só, no mesmo endereço.
const ESTATICO = process.env.EXPORT_ESTATICO === "1";

// Endereço da API (FastAPI) usado pelo proxy no desenvolvimento.
const API_INTERNA = process.env.API_URL ?? "http://127.0.0.1:8000";

const desenvolvimento: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // O proxy corta a conexão em 30s por padrão. Indexar um edital grande
    // ou uma resposta longa do agente pode demorar mais: damos 10 minutos.
    proxyTimeout: 10 * 60 * 1000,
  },
  // Não comprimir as respostas: compressão segura o streaming (SSE) até juntar dados
  compress: false,
  // Proxy: /api/editais -> http://127.0.0.1:8000/editais
  // Assim front e API ficam na mesma origem (sem CORS e sem bloqueio entre portas)
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_INTERNA}/:path*` }];
  },
};

const producao: NextConfig = {
  // Exportação estática não suporta rewrites, cacheComponents nem partialPrefetching
  output: "export",
  images: { unoptimized: true },
};

const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  ...(ESTATICO ? producao : desenvolvimento),
};

export default nextConfig;
