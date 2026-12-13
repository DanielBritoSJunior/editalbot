# 📚 EditalBot

Assistente de IA que responde perguntas sobre editais de concurso público, **citando a página** de onde tirou cada informação.

Construído com **RAG** (Retrieval-Augmented Generation) usando LangChain, Chroma e Gemini, exposto por uma **API em FastAPI com streaming**.

> 🚧 Em desenvolvimento. Fase atual: **2, API com FastAPI**.

## Como funciona

```
PREPARAÇÃO (uma vez por edital)
PDF → páginas → pedaços (chunks) → embeddings → Chroma

PERGUNTA (a cada mensagem)
pergunta → busca os 4 trechos mais parecidos → prompt com os trechos → Gemini → resposta com [p. N]
```

## Stack

- **Python 3.11+**
- **LangChain** (orquestração e LCEL)
- **Gemini** (`gemini-3.5-flash-lite` para chat, `gemini-embedding-001` para embeddings)
- **Chroma** (vector store local)
- **FastAPI** + **Uvicorn** (API REST com Server-Sent Events)

## Rodando localmente (Windows)

```powershell
cd backend

# 1. Criar e ativar o ambiente virtual
python -m venv .venv
.venv\Scripts\activate

# 2. Instalar dependências
pip install -r requirements.txt

# 3. Configurar a chave
copy .env.example .env
# abra o .env e cole sua chave do https://aistudio.google.com/apikey

# 4. Subir a API
uvicorn app.main:app --reload
```

Abra **http://localhost:8000/docs** para testar todas as rotas pelo navegador (Swagger).

### Ou pelo terminal (sem API)

```powershell
python -m app.ingest data/edital.pdf   # indexar
python -m app.rag data/edital.pdf      # conversar
```

## API

| Método | Rota | O que faz |
|---|---|---|
| `GET` | `/health` | Verifica se a API está no ar |
| `GET` | `/editais` | Lista os editais já indexados |
| `POST` | `/upload` | Envia um PDF (multipart, campo `arquivo`) e indexa. Retorna o `edital_id` |
| `POST` | `/chat` | `{edital_id, pergunta}` → `{resposta, fontes}` |
| `POST` | `/chat/stream` | Igual ao `/chat`, mas com a resposta em streaming (SSE) |

### Formato do streaming

```
data: {"tipo": "fontes", "fontes": [7, 13]}
data: {"tipo": "token", "texto": "A prova objetiva"}
data: {"tipo": "token", "texto": " será em 23/08..."}
data: {"tipo": "fim"}
```

As fontes chegam **antes** do texto, para o front já mostrar as páginas consultadas enquanto a resposta é gerada.

Para ver o streaming no terminal:

```powershell
python scripts/testar_stream.py edital "Quando é a prova?"
```

## Estrutura

```
backend/
├── app/
│   ├── main.py         # API FastAPI (rotas)
│   ├── config.py       # configurações (.env, chunks, top-k, CORS)
│   ├── vectorstore.py  # Chroma + embeddings
│   ├── ingest.py       # PDF → Chroma
│   └── rag.py          # busca + geração (normal e streaming)
├── scripts/
│   └── testar_stream.py
├── data/               # PDFs enviados
└── requirements.txt
```

## Decisões técnicas

- **Chunks de 1000 caracteres com overlap de 150:** equilíbrio entre contexto suficiente e precisão na busca.
- **Prompt com regra explícita de "não inventar":** se a informação não estiver nos trechos, o bot diz que não encontrou.
- **Uma coleção do Chroma por edital:** permite trabalhar com vários editais sem misturar informações.
- **Modelo configurável pelo `.env`:** modelos de LLM são descontinuados com frequência; trocar de modelo não exige mudar código.
- **Streaming com SSE:** o usuário vê a resposta sendo escrita, o que reduz a sensação de espera.
- **Ingestão em thread separada e em lotes, com retry:** não trava a API e respeita o limite de requisições do plano gratuito do Gemini.
- **Validação de upload:** só aceita PDF real (checa a assinatura `%PDF`), com limite de tamanho, e salva com nome sanitizado.
- **Cache do RAG por edital:** o retriever e a chain são criados uma vez, não a cada pergunta.

## Roadmap

- [x] Fase 1: RAG no terminal
- [x] Fase 2: API com FastAPI + streaming
- [ ] Fase 3: agente com LangGraph (tools: busca, dias até a prova, cronograma)
- [ ] Fase 4: front-end em Next.js
- [ ] Fase 5: LangSmith, evals, Docker e deploy
