"""API do EditalBot (FastAPI).

Rodar:
    uvicorn app.main:app --reload

Documentação interativa (Swagger): http://localhost:8000/docs
"""
import json
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import config
from app.ingest import ErroIngestao, ingerir
from app.rag import EditalRAG
from app.vectorstore import colecao_existe, listar_colecoes, nome_colecao

app = FastAPI(
    title="EditalBot API",
    description="Converse com editais de concurso usando RAG (LangChain + Chroma + Gemini).",
    version="0.2.0",
)

# CORS: permite que o front (Next.js, porta 3000) chame a API
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Cache: cria o RAG de cada edital uma vez só, em vez de a cada pergunta
_rags: dict[str, EditalRAG] = {}


def get_rag(edital_id: str) -> EditalRAG:
    if edital_id not in _rags:
        if not colecao_existe(edital_id):
            raise HTTPException(404, f"Edital '{edital_id}' não encontrado. Faça o upload primeiro.")
        try:
            _rags[edital_id] = EditalRAG(edital_id)
        except RuntimeError as erro:  # chave da API ausente
            raise HTTPException(500, str(erro)) from erro
    return _rags[edital_id]


# ---------- Schemas (formato dos dados de entrada e saída) ----------

class PerguntaIn(BaseModel):
    edital_id: str = Field(examples=["edital"])
    pergunta: str = Field(min_length=2, max_length=1000, examples=["Quando é a prova?"])


class RespostaOut(BaseModel):
    resposta: str
    fontes: list[int]


class UploadOut(BaseModel):
    edital_id: str
    paginas: int
    pedacos: int


# ---------- Rotas ----------

@app.get("/health")
def health():
    """Verifica se a API está no ar."""
    return {"status": "ok", "modelo": config.CHAT_MODEL}


@app.get("/editais")
def editais() -> list[str]:
    """Lista os editais já indexados."""
    return listar_colecoes()


@app.post("/upload", response_model=UploadOut)
async def upload(arquivo: UploadFile = File(...)):
    """Recebe o PDF de um edital, salva e indexa no Chroma."""
    if not (arquivo.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Envie um arquivo .pdf")

    conteudo = await arquivo.read()
    if len(conteudo) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"Arquivo maior que {config.MAX_UPLOAD_MB} MB")
    if not conteudo.startswith(b"%PDF"):
        raise HTTPException(400, "O arquivo não parece ser um PDF válido")

    # Nome do arquivo salvo = id do edital (evita nomes estranhos e caminhos maliciosos)
    edital_id = nome_colecao(arquivo.filename)
    destino = Path(config.DATA_DIR) / f"{edital_id}.pdf"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(conteudo)

    try:
        # A ingestão é lenta e bloqueante: roda numa thread pra não travar a API
        info = await run_in_threadpool(ingerir, str(destino))
    except ErroIngestao as erro:
        raise HTTPException(422, str(erro)) from erro
    except RuntimeError as erro:
        raise HTTPException(500, str(erro)) from erro

    _rags.pop(edital_id, None)  # se reindexou, descarta o RAG antigo do cache
    return info


@app.post("/chat", response_model=RespostaOut)
def chat(dados: PerguntaIn):
    """Responde a pergunta de uma vez (sem streaming)."""
    return get_rag(dados.edital_id).responder(dados.pergunta)


@app.post("/chat/stream")
def chat_stream(dados: PerguntaIn):
    """Responde em streaming (Server-Sent Events).

    Eventos enviados, nesta ordem:
      {"tipo": "fontes", "fontes": [7, 13]}
      {"tipo": "token",  "texto": "A prova..."}   (vários)
      {"tipo": "fim"}
    Em caso de erro: {"tipo": "erro", "mensagem": "..."}
    """
    rag = get_rag(dados.edital_id)

    def eventos():
        def sse(payload: dict) -> str:
            return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

        try:
            fontes, tokens = rag.responder_stream(dados.pergunta)
            yield sse({"tipo": "fontes", "fontes": fontes})
            for pedaco in tokens:
                yield sse({"tipo": "token", "texto": pedaco})
            yield sse({"tipo": "fim"})
        except Exception as erro:  # ex.: limite da API do Gemini
            yield sse({"tipo": "erro", "mensagem": str(erro)})

    return StreamingResponse(eventos(), media_type="text/event-stream")
