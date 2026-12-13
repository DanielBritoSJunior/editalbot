"""Configurações centrais do projeto, lidas do arquivo .env."""
import os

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


# Pasta onde os PDFs enviados pela API ficam salvos
DATA_DIR = os.getenv("DATA_DIR", "./data")

# Tamanho máximo de upload (MB)
MAX_UPLOAD_MB = 20

# Limites do demo público (0 = sem limite). Protegem a cota da sua chave do Gemini.
LIMITE_PERGUNTAS_POR_HORA = int(os.getenv("LIMITE_PERGUNTAS_POR_HORA", "0"))
LIMITE_UPLOADS_POR_DIA = int(os.getenv("LIMITE_UPLOADS_POR_DIA", "0"))
MAX_PAGINAS = int(os.getenv("MAX_PAGINAS", "0"))

# Origens que podem chamar a API (o front em Next.js roda na 3000)
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")


def checar_chave() -> None:
    # Lança exceção em vez de encerrar o programa: na API, sys.exit derrubaria o servidor
    if not GOOGLE_API_KEY or GOOGLE_API_KEY == "cole_sua_chave_aqui":
        raise RuntimeError(
            "GOOGLE_API_KEY não encontrada. "
            "Copie .env.example para .env e cole sua chave do Google AI Studio."
        )
