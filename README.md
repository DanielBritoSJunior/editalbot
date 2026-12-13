# 📚 EditalBot

Assistente de IA que responde perguntas sobre editais de concurso público, **citando a página** de onde tirou cada informação.

Construído com **RAG** (Retrieval-Augmented Generation) e um **agente com ferramentas** (LangChain + LangGraph), usando Chroma e Gemini, exposto por uma **API em FastAPI com streaming**.

> 🚧 Em desenvolvimento. Fase atual: **3, agente com LangGraph**.

## Como funciona

```
PREPARAÇÃO (uma vez por edital)
PDF → páginas → pedaços (chunks) → embeddings → Chroma

PERGUNTA (a cada mensagem)
pergunta → busca os 4 trechos mais parecidos → prompt com os trechos → Gemini → resposta com [p. N]
```

### Modo agente

No modo agente, o modelo **decide sozinho** quais ferramentas usar, em que ordem e quantas vezes:

| Ferramenta | Para quê |
|---|---|
| 🔍 `buscar_no_edital` | Qualquer informação do edital (RAG) |
| 📅 `dias_ate_prova` | Quantos dias faltam até a prova |
| 🗓️ `gerar_cronograma` | Plano de estudos semanal até a prova |

Exemplo, para *"Monta um cronograma de estudos até a prova"*:

```
🔍 buscar_no_edital("data da prova objetiva")
🔍 buscar_no_edital("disciplinas conhecimentos gerais e específicos")
🗓️ gerar_cronograma(data_prova="2027-03-14", disciplinas=[...])
🤖 Aqui está seu cronograma... [p. 7] [p. 13]
```

O agente também tem **memória de conversa**: perguntas de acompanhamento como *"e a de português?"* funcionam.

## Stack

- **Python 3.11+**
- **LangChain** (orquestração, LCEL e `create_agent`)
- **LangGraph** (execução do agente e memória com checkpointer)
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
python -m app.rag data/edital.pdf      # conversar (RAG simples)
python -m app.agent data/edital.pdf    # conversar com o agente
```

## API

| Método | Rota | O que faz |
|---|---|---|
| `GET` | `/health` | Verifica se a API está no ar |
| `GET` | `/editais` | Lista os editais já indexados |
| `POST` | `/upload` | Envia um PDF (multipart, campo `arquivo`) e indexa. Retorna o `edital_id` |
| `POST` | `/chat` | `{edital_id, pergunta}` → `{resposta, fontes}` |
| `POST` | `/chat/stream` | Igual ao `/chat`, mas com a resposta em streaming (SSE) |
| `POST` | `/agente` | `{edital_id, pergunta, conversa_id?}` → agente com ferramentas e memória, em streaming (SSE) |

### Formato do streaming

```
data: {"tipo": "fontes", "fontes": [7, 13]}
data: {"tipo": "token", "texto": "A prova objetiva"}
data: {"tipo": "token", "texto": " será em 23/08..."}
data: {"tipo": "fim"}
```

As fontes chegam **antes** do texto, para o front já mostrar as páginas consultadas enquanto a resposta é gerada.

No `/agente`, chegam também eventos `{"tipo": "ferramenta", "nome": ..., "args": ...}` a cada ferramenta que o agente decide usar, e o evento `fim` traz o `conversa_id`, que deve ser reenviado para o agente lembrar da conversa.

Para testar pelo terminal, passando pela API:

```powershell
python scripts/testar_stream.py edital "Quando é a prova?"   # RAG
python scripts/testar_agente.py edital                      # agente, com memória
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
- **Tools com lógica determinística:** contas de datas e a distribuição do cronograma ficam em Python, não no LLM, que costuma errar aritmética. O modelo só decide *quando* usar e *com quais argumentos*.
- **Tool de busca criada por closure:** cada agente tem a busca "presa" ao seu edital, sem precisar passar o id como argumento (o modelo não consegue buscar no edital errado).
- **Memória por `thread_id` = edital + conversa:** conversas de editais diferentes nunca se misturam. Hoje a memória fica em RAM (`InMemorySaver`); em produção, bastaria trocar por um checkpointer em banco.
- **Data de hoje no system prompt:** sem isso, o modelo não sabe "quanto falta" para nada.

## Roadmap

- [x] Fase 1: RAG no terminal
- [x] Fase 2: API com FastAPI + streaming
- [x] Fase 3: agente com LangGraph (tools: busca, dias até a prova, cronograma)
- [ ] Fase 4: front-end em Next.js
- [ ] Fase 5: LangSmith, evals, Docker e deploy
