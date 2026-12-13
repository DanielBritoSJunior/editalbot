"""Etapa de PERGUNTA do RAG: busca trechos relevantes e gera a resposta.

Uso (chat no terminal):
    python -m app.rag data/edital.pdf

Também é usado pela API (rotas POST /chat e POST /chat/stream).
"""
import sys
from collections.abc import Iterator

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

SEM_TRECHOS = "Não encontrei nada no edital. Ele foi indexado?"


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
        self.db = get_vectorstore(colecao)
        self.retriever = self.db.as_retriever(
            search_kwargs={"k": config.TOP_K}
        )
        llm = ChatGoogleGenerativeAI(model=config.CHAT_MODEL)
        # LCEL: prompt -> modelo -> texto
        self.chain = PROMPT | llm | StrOutputParser()

    def buscar(self, pergunta: str) -> list[Document]:
        # RETRIEVAL: busca os trechos mais parecidos com a pergunta
        return self.retriever.invoke(pergunta)

    def responder(self, pergunta: str) -> dict:
        docs = self.buscar(pergunta)
        if not docs:
            return {"resposta": SEM_TRECHOS, "fontes": []}
        # GENERATION: o modelo responde usando só esses trechos
        resposta = self.chain.invoke(
            {"contexto": formatar_contexto(docs), "pergunta": pergunta}
        )
        return {"resposta": resposta, "fontes": paginas_fonte(docs)}

    def responder_stream(self, pergunta: str) -> tuple[list[int], Iterator[str]]:
        """Igual ao responder, mas devolve a resposta em pedaços (streaming).

        Retorna as fontes logo de cara e um iterador com os pedaços de texto.
        """
        docs = self.buscar(pergunta)
        if not docs:
            return [], iter([SEM_TRECHOS])
        tokens = self.chain.stream(
            {"contexto": formatar_contexto(docs), "pergunta": pergunta}
        )
        return paginas_fonte(docs), tokens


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
        # No terminal também usamos streaming: o texto aparece aos poucos
        fontes, tokens = rag.responder_stream(pergunta)
        print("\n🤖 ", end="", flush=True)
        for pedaco in tokens:
            print(pedaco, end="", flush=True)
        print(f"\n   📑 Páginas consultadas: {fontes}\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python -m app.rag caminho/do/edital.pdf")
    try:
        chat_terminal(sys.argv[1])
    except RuntimeError as erro:
        sys.exit(f"❌ {erro}")
