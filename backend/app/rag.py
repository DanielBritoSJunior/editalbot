"""Etapa de PERGUNTA do RAG: busca trechos relevantes e gera a resposta.

Uso (chat no terminal):
    python -m app.rag data/edital.pdf
"""
import sys

from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI

from app import config
from app.vectorstore import get_vectorstore, nome_colecao

PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "Você é o EditalBot, um assistente que ajuda candidatos a entender "
        "editais de concurso público.\n"
        "Regras:\n"
        "- Responda APENAS com base nos trechos do edital fornecidos.\n"
        "- Se a informação não estiver nos trechos, diga claramente que não "
        "encontrou no edital. Nunca invente.\n"
        "- Cite a página de cada informação no formato [p. N].\n"
        "- Seja direto e organizado; use listas quando ajudar.",
    ),
    ("human", "Trechos do edital:\n{contexto}\n\nPergunta: {pergunta}"),
])


def formatar_contexto(docs: list[Document]) -> str:
    # PyPDFLoader conta páginas a partir de 0; somamos 1 para bater com o PDF
    return "\n\n---\n\n".join(
        f"[p. {d.metadata.get('page', 0) + 1}]\n{d.page_content}" for d in docs
    )


def paginas_fonte(docs: list[Document]) -> list[int]:
    return sorted({d.metadata.get("page", 0) + 1 for d in docs})


class EditalRAG:
    def __init__(self, colecao: str):
        config.checar_chave()
        self.retriever = get_vectorstore(colecao).as_retriever(
            search_kwargs={"k": config.TOP_K}
        )
        llm = ChatGoogleGenerativeAI(model=config.CHAT_MODEL)
        # LCEL: prompt -> modelo -> texto
        self.chain = PROMPT | llm | StrOutputParser()

    def responder(self, pergunta: str) -> dict:
        # 1. RETRIEVAL: busca os trechos mais parecidos com a pergunta
        docs = self.retriever.invoke(pergunta)
        if not docs:
            return {
                "resposta": "Não encontrei nada no edital. Você rodou a ingestão?",
                "fontes": [],
            }
        # 2. GENERATION: o modelo responde usando só esses trechos
        resposta = self.chain.invoke(
            {"contexto": formatar_contexto(docs), "pergunta": pergunta}
        )
        return {"resposta": resposta, "fontes": paginas_fonte(docs)}


def chat_terminal(caminho_pdf: str) -> None:
    rag = EditalRAG(nome_colecao(caminho_pdf))
    print("💬 EditalBot pronto! Faça perguntas sobre o edital (ou 'sair').\n")
    while True:
        try:
            pergunta = input("Você: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if pergunta.lower() in {"sair", "exit", "q"}:
            break
        if not pergunta:
            continue
        r = rag.responder(pergunta)
        print(f"\n🤖 {r['resposta']}")
        print(f"   📑 Páginas consultadas: {r['fontes']}\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python -m app.rag caminho/do/edital.pdf")
    chat_terminal(sys.argv[1])
