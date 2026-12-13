# 📚 EditalBot

Assistente de IA que responde perguntas sobre editais de concurso público, **citando a página** de onde tirou cada informação.

Construído com **RAG** (Retrieval-Augmented Generation) usando LangChain, Chroma e Gemini.

> 🚧 Em desenvolvimento. Fase atual: **1, RAG no terminal**.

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

# 4. Colocar um edital em backend/data/ e indexar
python -m app.ingest data/edital.pdf

# 5. Conversar com o edital
python -m app.rag data/edital.pdf
```

## Estrutura

```
backend/
├── app/
│   ├── config.py       # configurações (.env, tamanho dos chunks, top-k)
│   ├── vectorstore.py  # Chroma + embeddings
│   ├── ingest.py       # PDF → Chroma
│   └── rag.py          # busca + geração da resposta
├── data/               # coloque os PDFs aqui
└── requirements.txt
```

## Decisões técnicas

- **Chunks de 1000 caracteres com overlap de 150:** equilíbrio entre contexto suficiente e precisão na busca.
- **Sem ajuste de `temperature`:** os modelos Gemini 3.x usam valores fixos de amostragem; a fidelidade ao edital é garantida pelo prompt.
- **Prompt com regra explícita de "não inventar":** se a informação não estiver nos trechos, o bot diz que não encontrou.
- **Uma coleção do Chroma por edital:** permite trabalhar com vários editais sem misturar informações.

## Roadmap

- [x] Fase 1: RAG no terminal
- [ ] Fase 2: API com FastAPI + streaming
- [ ] Fase 3: agente com LangGraph (tools: busca, dias até a prova, cronograma)
- [ ] Fase 4: front-end em Next.js
- [ ] Fase 5: LangSmith, evals, Docker e deploy
