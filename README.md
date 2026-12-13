# 📚 EditalBot

Assistente de IA que responde perguntas sobre editais de concurso público, **citando a página** de onde tirou cada informação.

Construído com **RAG** (Retrieval-Augmented Generation) e um **agente com ferramentas** (LangChain + LangGraph), usando Chroma e Gemini, exposto por uma **API em FastAPI com streaming** e uma **interface de chat em Next.js**.

> 🚧 Em desenvolvimento. Fase atual: **4, front-end em Next.js**.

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
| 🔍 `buscar_no_edital` | Qualquer informação do conteúdo do edital (RAG) |
| 📄 `info_do_edital` | Dados do arquivo (número de páginas), que não estão no texto |
| 📅 `dias_entre_datas` | Quantos dias faltam até a prova (a partir de hoje ou de uma data hipotética) |
| 🗓️ `gerar_cronograma` | Plano de estudos com horas proporcionais ao número de questões de cada disciplina |

Exemplo, para *"Monta um cronograma de estudos até a prova"*:

```
🔍 buscar_no_edital("data da prova objetiva")
🔍 buscar_no_edital("disciplinas e número de questões")
🗓️ gerar_cronograma(data_prova="2027-03-14", disciplinas=[{nome, questoes}, ...])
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
- **Next.js** + **Tailwind CSS** + **react-markdown** (interface de chat)

## Rodando localmente (Windows)

São dois terminais: um para a API (back-end) e outro para a interface (front-end).

### Terminal 1: API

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

### Terminal 2: interface

```powershell
cd frontend
npm install
npm run dev
```

Abra **http://localhost:3000**. Envie um edital, faça perguntas e clique nas citações `p. N` para abrir o PDF na página certa.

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
| `GET` | `/editais/{id}/pdf` | Devolve o PDF do edital (o front abre com `#page=N`) |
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
frontend/               # Next.js (detalhes em frontend/README.md)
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
- **Tools com lógica determinística:** contas de datas e a distribuição do cronograma ficam em Python, não no LLM, que costuma errar aritmética. O modelo só decide *quando* usar e *com quais argumentos*. O system prompt proíbe contas "de cabeça", e as ferramentas aceitam uma `data_inicio` hipotética, para o modelo não precisar calcular sozinho em simulações.
- **Cronograma com peso por questões:** a primeira versão fazia rodízio igual entre as disciplinas, e o próprio LLM priorizava melhor que ela. Agora as horas são proporcionais ao número de questões (com um mínimo de 3% para nenhuma matéria ser abandonada), e a lógica fica no código, testável.
- **Ferramenta para metadados (`info_do_edital`):** observando os passos do agente na interface, notei que ele fazia 6 buscas para descobrir quantas páginas o edital tem, porque o RAG só enxerga o texto. Uma ferramenta específica resolve em 1 chamada, com resposta exata.
- **Tool de busca criada por closure:** cada agente tem a busca "presa" ao seu edital, sem precisar passar o id como argumento (o modelo não consegue buscar no edital errado).
- **Memória por `thread_id` = edital + conversa:** conversas de editais diferentes nunca se misturam. Hoje a memória fica em RAM (`InMemorySaver`); em produção, bastaria trocar por um checkpointer em banco.
- **Data de hoje no system prompt:** sem isso, o modelo não sabe "quanto falta" para nada.
- **Proxy do Next.js (`rewrites`) para a API:** o navegador só fala com a porta do front, o que elimina CORS e bloqueios entre portas. O timeout do proxy foi aumentado para 10 minutos (o padrão de 30s cortaria a indexação de editais grandes) e a compressão foi desligada para não segurar o streaming.
- **Streaming lido com `fetch` + `ReadableStream`:** o `EventSource` nativo do navegador só faz GET, e a rota do agente é POST.
- **Citações viram links no front:** `[p. 7]` é convertido em um link para `/editais/{id}/pdf#page=7`, que o leitor de PDF do navegador abre direto na página.
- **Passos do agente visíveis na interface:** o usuário vê o que o agente está fazendo ("🔍 Buscando no edital…"), o que gera confiança e reduz a sensação de espera.
- **Rota do PDF só serve editais indexados:** o id precisa existir no Chroma, o que impede pedir arquivos arbitrários do servidor (path traversal).

## Roadmap

- [x] Fase 1: RAG no terminal
- [x] Fase 2: API com FastAPI + streaming
- [x] Fase 3: agente com LangGraph (tools: busca, dias até a prova, cronograma)
- [x] Fase 4: front-end em Next.js
- [ ] Fase 5: LangSmith, evals, Docker e deploy
