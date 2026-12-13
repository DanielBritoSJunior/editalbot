"""API do EditalBot (FastAPI).

Rodar:
    uvicorn app.main:app --reload

Documentação interativa (Swagger): http://localhost:8000/docs
"""
import json
import shutil
import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app import config
from app.agent import criar_agente, rodar_agente
from app.ingest import ErroIngestao, ingerir
from app.limites import LimitadorPorIP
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

# Limites por visitante (configurados no .env; 0 = sem limite)
limite_perguntas = LimitadorPorIP(config.LIMITE_PERGUNTAS_POR_HORA, 3600, "perguntas por hora")
limite_uploads = LimitadorPorIP(config.LIMITE_UPLOADS_POR_DIA, 86400, "envios de edital por dia")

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


_agentes: dict = {}


def get_agente(edital_id: str):
    if edital_id not in _agentes:
        if not colecao_existe(edital_id):
            raise HTTPException(404, f"Edital '{edital_id}' não encontrado. Faça o upload primeiro.")
        try:
            _agentes[edital_id] = criar_agente(edital_id)
        except RuntimeError as erro:
            raise HTTPException(500, str(erro)) from erro
    return _agentes[edital_id]


def sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


# ---------- Schemas (formato dos dados de entrada e saída) ----------

class PerguntaIn(BaseModel):
    edital_id: str = Field(examples=["edital"])
    pergunta: str = Field(min_length=2, max_length=1000, examples=["Quando é a prova?"])


class RespostaOut(BaseModel):
    resposta: str
    fontes: list[int]


class AgenteIn(PerguntaIn):
    conversa_id: str | None = Field(
        default=None,
        description="Envie o mesmo id para o agente lembrar da conversa. Vazio = nova conversa.",
    )


class UploadOut(BaseModel):
    edital_id: str
    paginas: int
    pedacos: int


# ---------- Rotas ----------

@app.get("/health")
def health():
    """Verifica se a API está no ar."""
    return {
        "status": "ok",
        "modelo": config.CHAT_MODEL,
        "limites": {
            "perguntas_por_hora": config.LIMITE_PERGUNTAS_POR_HORA or None,
            "uploads_por_dia": config.LIMITE_UPLOADS_POR_DIA or None,
            "max_paginas": config.MAX_PAGINAS or None,
        },
    }


@app.get("/editais")
def editais() -> list[str]:
    """Lista os editais já indexados."""
    return listar_colecoes()


@app.get("/editais/{edital_id}/pdf")
def baixar_pdf(edital_id: str):
    """Devolve o PDF do edital (o front abre direto na página citada com #page=N)."""
    # Só aceita ids que existem no Chroma: impede pedir arquivos arbitrários do servidor
    if not colecao_existe(edital_id):
        raise HTTPException(404, "Edital não encontrado")
    caminho = Path(config.DATA_DIR) / f"{edital_id}.pdf"
    if not caminho.exists():
        raise HTTPException(404, "PDF do edital não está na pasta data/")
    return FileResponse(
        caminho,
        media_type="application/pdf",
        # inline = abre no navegador em vez de baixar
        headers={"Content-Disposition": f'inline; filename="{edital_id}.pdf"'},
    )


@app.post("/upload", response_model=UploadOut)
async def upload(request: Request, arquivo: UploadFile = File(...)):
    """Recebe o PDF de um edital, salva e indexa no Chroma."""
    limite_uploads.verificar(request)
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

    # Indexa a partir de uma pasta temporária e só move para data/ se der certo:
    # assim um envio que falha não apaga nem estraga um edital que já existia
    with tempfile.TemporaryDirectory() as pasta_tmp:
        temporario = Path(pasta_tmp) / f"{edital_id}.pdf"
        temporario.write_bytes(conteudo)
        try:
            # A ingestão é lenta e bloqueante: roda numa thread pra não travar a API
            info = await run_in_threadpool(ingerir, str(temporario))
        except ErroIngestao as erro:
            raise HTTPException(422, str(erro)) from erro
        except RuntimeError as erro:
            raise HTTPException(500, str(erro)) from erro
        shutil.move(temporario, destino)

    # se reindexou, descarta o RAG e o agente antigos do cache
    _rags.pop(edital_id, None)
    _agentes.pop(edital_id, None)
    return info


@app.post("/chat", response_model=RespostaOut)
def chat(dados: PerguntaIn, request: Request):
    """Responde a pergunta de uma vez (sem streaming)."""
    limite_perguntas.verificar(request)
    return get_rag(dados.edital_id).responder(dados.pergunta)


@app.post("/chat/stream")
def chat_stream(dados: PerguntaIn, request: Request):
    """Responde em streaming (Server-Sent Events).

    Eventos enviados, nesta ordem:
      {"tipo": "fontes", "fontes": [7, 13]}
      {"tipo": "token",  "texto": "A prova..."}   (vários)
      {"tipo": "fim"}
    Em caso de erro: {"tipo": "erro", "mensagem": "..."}
    """
    limite_perguntas.verificar(request)
    rag = get_rag(dados.edital_id)

    def eventos():
        try:
            fontes, tokens = rag.responder_stream(dados.pergunta)
            yield sse({"tipo": "fontes", "fontes": fontes})
            for pedaco in tokens:
                yield sse({"tipo": "token", "texto": pedaco})
            yield sse({"tipo": "fim"})
        except Exception as erro:  # ex.: limite da API do Gemini
            yield sse({"tipo": "erro", "mensagem": str(erro)})

    return StreamingResponse(eventos(), media_type="text/event-stream")


@app.post("/agente")
def agente(dados: AgenteIn, request: Request):
    """Conversa com o AGENTE (Fase 3), em streaming (Server-Sent Events).

    O agente decide sozinho quais ferramentas usar (buscar no edital,
    calcular dias até a prova, gerar cronograma) e lembra da conversa
    quando você reenvia o mesmo `conversa_id`.

    Eventos enviados:
      {"tipo": "ferramenta", "nome": "buscar_no_edital", "args": {...}}
      {"tipo": "fontes", "fontes": [7, 13]}
      {"tipo": "token", "texto": "..."}                 (vários)
      {"tipo": "fim", "conversa_id": "..."}             guarde para a próxima pergunta
    Em caso de erro: {"tipo": "erro", "mensagem": "..."}
    """
    limite_perguntas.verificar(request)
    agente_edital = get_agente(dados.edital_id)
    # O id da memória inclui o edital, para conversas de editais diferentes não se misturarem
    conversa_id = dados.conversa_id or str(uuid.uuid4())
    thread = f"{dados.edital_id}:{conversa_id}"

    def eventos():
        try:
            for ev in rodar_agente(agente_edital, dados.pergunta, thread):
                if ev["tipo"] == "fim":
                    ev = {"tipo": "fim", "conversa_id": conversa_id}
                yield sse(ev)
        except Exception as erro:  # ex.: limite da API do Gemini
            yield sse({"tipo": "erro", "mensagem": str(erro)})

    return StreamingResponse(eventos(), media_type="text/event-stream")
