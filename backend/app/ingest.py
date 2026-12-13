"""Etapa de PREPARAÇÃO do RAG: PDF -> pedaços -> embeddings -> Chroma.

Uso pelo terminal:
    python -m app.ingest data/edital.pdf

Também é chamado pela API (rota POST /upload).
"""
import sys
import time
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app import config
from app.vectorstore import get_vectorstore, nome_colecao


class ErroIngestao(Exception):
    """Erro esperado durante a ingestão (arquivo inválido, PDF sem texto, API fora)."""


def ingerir(caminho_pdf: str, log=print) -> dict:
    config.checar_chave()

    if not Path(caminho_pdf).exists():
        raise ErroIngestao(f"Arquivo não encontrado: {caminho_pdf}")

    # 1. LOADER: lê o PDF. Cada página vira um Document com metadata["page"]
    log(f"📄 Lendo {caminho_pdf}...")
    try:
        paginas = PyPDFLoader(caminho_pdf).load()
    except Exception as erro:
        raise ErroIngestao(f"Não consegui ler o PDF: {erro}") from erro
    log(f"   {len(paginas)} páginas carregadas")
    if config.MAX_PAGINAS and len(paginas) > config.MAX_PAGINAS:
        raise ErroIngestao(
            f"O PDF tem {len(paginas)} páginas, e o limite deste servidor é {config.MAX_PAGINAS}."
        )

    # 2. SPLITTER: quebra em pedaços menores, com sobreposição
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.CHUNK_SIZE,
        chunk_overlap=config.CHUNK_OVERLAP,
    )
    chunks = [c for c in splitter.split_documents(paginas) if c.page_content.strip()]
    if not chunks:
        # Acontece com PDF escaneado (imagem): não tem texto para extrair
        raise ErroIngestao(
            "O PDF não tem texto extraível. Ele pode ser um documento escaneado (imagem)."
        )
    log(f"✂️  {len(chunks)} pedaços gerados")

    # 3 + 4. EMBEDDINGS + VECTOR STORE: vetoriza e salva no Chroma
    colecao = nome_colecao(caminho_pdf)
    db = get_vectorstore(colecao)
    db.reset_collection()  # se indexar de novo o mesmo edital, recria do zero
    log("🔢 Gerando embeddings e salvando no Chroma (pode levar um pouco)...")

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
                log(f"   ⏳ Limite da API atingido, aguardando {espera}s... ({erro.__class__.__name__})")
                time.sleep(espera)
        else:
            raise ErroIngestao("Não consegui gerar os embeddings. Tente de novo mais tarde.")
        log(f"   {min(i + lote, len(chunks))}/{len(chunks)} pedaços salvos")

    log(f"✅ Pronto! Coleção '{colecao}' criada em {config.CHROMA_DIR}")
    return {"edital_id": colecao, "paginas": len(paginas), "pedacos": len(chunks)}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python -m app.ingest caminho/do/edital.pdf")
    try:
        ingerir(sys.argv[1])
    except (ErroIngestao, RuntimeError) as erro:
        sys.exit(f"❌ {erro}")
