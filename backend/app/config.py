"""Configurações centrais do projeto, lidas do arquivo .env."""
import os
import sys

from dotenv import load_dotenv

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
CHAT_MODEL = os.getenv("CHAT_MODEL", "gemini-3.5-flash-lite")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-001")
CHROMA_DIR = os.getenv("CHROMA_DIR", "./chroma_db")

# Tamanho dos pedaços de texto (chunks). Ajuste e compare os resultados!
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

# Quantos trechos buscar por pergunta
TOP_K = 4


def checar_chave() -> None:
    if not GOOGLE_API_KEY or GOOGLE_API_KEY == "cole_sua_chave_aqui":
        sys.exit(
            "❌ GOOGLE_API_KEY não encontrada.\n"
            "   Copie .env.example para .env e cole sua chave do Google AI Studio."
        )
