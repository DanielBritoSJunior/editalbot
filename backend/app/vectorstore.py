"""Acesso ao banco de vetores (Chroma) e ao modelo de embeddings."""
import re
from pathlib import Path

from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app import config


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    return GoogleGenerativeAIEmbeddings(model=config.EMBEDDING_MODEL)


def nome_colecao(caminho_pdf: str) -> str:
    """Gera um nome de coleção válido a partir do nome do arquivo.

    Cada edital vira uma coleção separada no Chroma.
    Ex: 'Edital PF 2026.pdf' -> 'edital-pf-2026'
    """
    base = Path(caminho_pdf).stem.lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return (base or "edital")[:60].ljust(3, "x")


def get_vectorstore(colecao: str) -> Chroma:
    return Chroma(
        collection_name=colecao,
        embedding_function=get_embeddings(),
        persist_directory=config.CHROMA_DIR,
    )
