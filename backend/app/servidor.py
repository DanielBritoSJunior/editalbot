"""Servidor de PRODUÇÃO: API + front no mesmo endereço (um container só).

    /api/...  -> a API do EditalBot (app/main.py)
    /         -> o front em Next.js, exportado como páginas estáticas

Rodar (o Dockerfile já faz isso):
    uvicorn app.servidor:servidor --host 0.0.0.0 --port 7860

No desenvolvimento continue usando `uvicorn app.main:app --reload` + `npm run dev`.
"""
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import config
from app.ingest import ErroIngestao, ingerir
from app.main import app as api
from app.vectorstore import colecao_existe, nome_colecao

PASTA_FRONT = Path(os.getenv("STATIC_DIR", "static"))


def indexar_exemplos() -> None:
    """Indexa PDFs que já vêm na pasta data/ (ex.: um edital de exemplo para o demo).

    O disco do plano gratuito é temporário: a cada reinício o Chroma começa vazio.
    Assim o demo sempre abre com pelo menos um edital pronto para testar.
    """
    for pdf in sorted(Path(config.DATA_DIR).glob("*.pdf")):
        if colecao_existe(nome_colecao(str(pdf))):
            continue
        try:
            print(f"📚 Indexando edital de exemplo: {pdf.name}")
            ingerir(str(pdf))
        except (ErroIngestao, RuntimeError) as erro:
            print(f"⚠️ Não consegui indexar {pdf.name}: {erro}")


@asynccontextmanager
async def ao_iniciar(_: FastAPI):
    # Em segundo plano, para o site subir na hora enquanto o exemplo indexa
    threading.Thread(target=indexar_exemplos, daemon=True).start()
    yield


servidor = FastAPI(title="EditalBot", lifespan=ao_iniciar, docs_url=None, redoc_url=None)
servidor.mount("/api", api)  # documentação da API em /api/docs

if PASTA_FRONT.exists():
    # html=True: "/" serve o index.html
    servidor.mount("/", StaticFiles(directory=PASTA_FRONT, html=True), name="front")
else:
    print(f"⚠️ Pasta do front não encontrada ({PASTA_FRONT}). Servindo só a API em /api.")
