"""Etapa de PREPARAÇÃO do RAG: PDF -> pedaços -> embeddings -> Chroma.

Uso:
    python -m app.ingest data/edital.pdf
"""
import sys
import time
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app import config
from app.vectorstore import get_vectorstore, nome_colecao


def ingerir(caminho_pdf: str) -> str:
    config.checar_chave()

    if not Path(caminho_pdf).exists():
        sys.exit(f"❌ Arquivo não encontrado: {caminho_pdf}")

    # 1. LOADER: lê o PDF. Cada página vira um Document com metadata["page"]
    print(f"📄 Lendo {caminho_pdf}...")
    paginas = PyPDFLoader(caminho_pdf).load()
    print(f"   {len(paginas)} páginas carregadas")

    # 2. SPLITTER: quebra em pedaços menores, com sobreposição
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.CHUNK_SIZE,
        chunk_overlap=config.CHUNK_OVERLAP,
    )
    chunks = splitter.split_documents(paginas)
    chunks = [c for c in chunks if c.page_content.strip()]
    print(f"✂️  {len(chunks)} pedaços gerados")

    # 3 + 4. EMBEDDINGS + VECTOR STORE: vetoriza e salva no Chroma
    colecao = nome_colecao(caminho_pdf)
    db = get_vectorstore(colecao)
    db.reset_collection()  # se rodar de novo com o mesmo edital, recria do zero
    print("🔢 Gerando embeddings e salvando no Chroma (pode levar um pouco)...")
    # Envia em lotes: o plano gratuito do Gemini limita requisições por minuto
    lote = 50
    for i in range(0, len(chunks), lote):
        parte = chunks[i:i + lote]
        for tentativa in range(5):
            try:
                db.add_documents(parte)
                break
            except Exception as erro:  # geralmente 429 (limite de uso)
                espera = 20 * (tentativa + 1)
                print(f"   ⏳ Limite da API atingido, aguardando {espera}s... ({erro.__class__.__name__})")
                time.sleep(espera)
        else:
            sys.exit("❌ Não consegui gerar os embeddings. Tente de novo mais tarde.")
        print(f"   {min(i + lote, len(chunks))}/{len(chunks)} pedaços salvos")

    print(f"✅ Pronto! Coleção '{colecao}' criada em {config.CHROMA_DIR}")
    return colecao


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python -m app.ingest caminho/do/edital.pdf")
    ingerir(sys.argv[1])
