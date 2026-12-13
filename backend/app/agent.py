"""Fase 3: AGENTE com ferramentas (tools) e memória de conversa.

Diferença para o RAG (rag.py):
- RAG: sempre faz a mesma coisa (busca -> responde).
- Agente: o modelo DECIDE quais ferramentas usar, em que ordem e quantas vezes.

Uso (chat no terminal):
    python -m app.agent data/edital.pdf
"""
import math
import re
import sys
import uuid
from collections.abc import Iterator
from datetime import date, datetime

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver

from app import config
from app.rag import EditalRAG, formatar_contexto
from app.vectorstore import nome_colecao

# Memória das conversas. Fica na RAM: reiniciou a API, a memória zera.
# (Em produção, troca-se por um checkpointer em banco, ex.: SQLite ou Postgres.)
MEMORIA = InMemorySaver()

SYSTEM_PROMPT = """Você é o EditalBot, um assistente que ajuda candidatos a entender \
editais de concurso público e a se preparar para a prova.

Hoje é {hoje}.

Ferramentas disponíveis:
- buscar_no_edital: use SEMPRE que precisar de qualquer informação do edital \
(datas, taxa, cargos, requisitos, disciplinas, conteúdo programático). \
Pode chamar várias vezes, com buscas diferentes.
- dias_ate_prova: calcula quantos dias faltam até uma data.
- gerar_cronograma: monta um plano de estudos. Antes de usar, descubra no edital \
a data da prova e as disciplinas.

Regras:
- Nunca invente informações do edital. Se não encontrar, diga que não encontrou.
- Cite a página de cada informação tirada do edital no formato [p. N].
- Seja direto e organizado; use listas e tabelas quando ajudar.
- Responda sempre em português."""


# ---------- Ferramentas (tools) ----------
# A docstring de cada tool é o que o modelo lê para decidir quando usá-la.
# Escrever boas descrições aqui é engenharia de prompt!

def _ler_data(texto: str) -> date:
    texto = texto.strip()
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ValueError(f"Data inválida: '{texto}'. Use o formato AAAA-MM-DD.")


@tool
def dias_ate_prova(data_prova: str) -> str:
    """Calcula quantos dias faltam a partir de hoje até a data da prova.

    Args:
        data_prova: data da prova no formato AAAA-MM-DD (ex: 2027-03-14).
    """
    try:
        alvo = _ler_data(data_prova)
    except ValueError as erro:
        return str(erro)
    dias = (alvo - date.today()).days
    if dias < 0:
        return f"A data {alvo:%d/%m/%Y} já passou (foi há {-dias} dias)."
    if dias == 0:
        return "A prova é hoje!"
    return f"Faltam {dias} dias para {alvo:%d/%m/%Y} (cerca de {dias // 7} semanas)."


@tool
def gerar_cronograma(data_prova: str, disciplinas: list[str], horas_por_dia: float = 2.0) -> str:
    """Gera um cronograma de estudos semanal, de hoje até a data da prova.

    Distribui as disciplinas em rodízio pelas semanas e reserva a última
    semana para revisão geral.

    Args:
        data_prova: data da prova no formato AAAA-MM-DD.
        disciplinas: lista com os nomes das disciplinas cobradas no edital.
        horas_por_dia: horas de estudo por dia (padrão: 2).
    """
    try:
        alvo = _ler_data(data_prova)
    except ValueError as erro:
        return str(erro)
    if not disciplinas:
        return "Informe ao menos uma disciplina."

    dias = (alvo - date.today()).days
    if dias <= 0:
        return "A data da prova já passou ou é hoje: não dá para montar um cronograma."

    semanas = max(1, math.ceil(dias / 7))
    semanas_estudo = semanas - 1 if semanas > 1 else 1  # última semana = revisão
    horas_semana = horas_por_dia * 7

    # Cada semana foca em até 3 disciplinas, em rodízio
    por_semana = min(3, len(disciplinas))
    linhas = ["| Semana | Foco | Horas |", "|---|---|---|"]
    indice = 0
    for s in range(1, semanas_estudo + 1):
        foco = [disciplinas[(indice + k) % len(disciplinas)] for k in range(por_semana)]
        indice += por_semana
        linhas.append(f"| {s} | {', '.join(foco)} | {horas_semana:.0f}h |")
    if semanas > 1:
        linhas.append(f"| {semanas} | Revisão geral + simulados | {horas_semana:.0f}h |")

    total = horas_por_dia * dias
    return (
        f"Cronograma: {dias} dias até {alvo:%d/%m/%Y}, {horas_por_dia:g}h por dia "
        f"(~{total:.0f}h no total).\n\n" + "\n".join(linhas)
    )


def criar_busca(rag: EditalRAG):
    """Cria a tool de busca 'presa' a um edital específico (closure)."""

    @tool
    def buscar_no_edital(consulta: str) -> str:
        """Busca trechos relevantes no edital do concurso.

        Use para qualquer informação do edital: datas (inscrição, prova),
        taxa, cargos, vagas, requisitos, disciplinas e conteúdo programático.
        Os trechos vêm com a página no formato [p. N].

        Args:
            consulta: o que procurar, em linguagem natural (ex: "data da prova objetiva").
        """
        docs = rag.buscar(consulta)
        return formatar_contexto(docs) if docs else "Nenhum trecho encontrado no edital."

    return buscar_no_edital


# ---------- O agente ----------

def criar_agente(edital_id: str, modelo=None):
    rag = EditalRAG(edital_id)
    llm = modelo or ChatGoogleGenerativeAI(model=config.CHAT_MODEL)
    return create_agent(
        model=llm,
        tools=[criar_busca(rag), dias_ate_prova, gerar_cronograma],
        system_prompt=SYSTEM_PROMPT.format(hoje=date.today().strftime("%d/%m/%Y")),
        checkpointer=MEMORIA,
    )


def _paginas(texto: str) -> set[int]:
    return {int(n) for n in re.findall(r"\[p\. (\d+)\]", texto)}


def _texto(mensagem) -> str:
    """Extrai só o texto de uma mensagem (o Gemini às vezes manda partes em lista)."""
    conteudo = mensagem.content
    if isinstance(conteudo, str):
        return conteudo
    return "".join(
        parte.get("text", "") if isinstance(parte, dict) else str(parte)
        for parte in conteudo
        if not isinstance(parte, dict) or parte.get("type", "text") == "text"
    )


def rodar_agente(agente, pergunta: str, conversa_id: str) -> Iterator[dict]:
    """Executa o agente e devolve eventos conforme ele trabalha.

    Eventos:
      {"tipo": "ferramenta", "nome": "...", "args": {...}}   o agente decidiu usar uma tool
      {"tipo": "fontes", "fontes": [...]}                    páginas consultadas até agora
      {"tipo": "token", "texto": "..."}                      pedaço da resposta final
      {"tipo": "fim", "conversa_id": "..."}
    """
    # thread_id separa as memórias: cada conversa tem a sua
    cfg = {"configurable": {"thread_id": conversa_id}}
    entrada = {"messages": [{"role": "user", "content": pergunta}]}
    fontes: set[int] = set()

    # Dois modos ao mesmo tempo:
    # - "updates": cada passo concluído (modelo pediu tool, tool respondeu)
    # - "messages": tokens do modelo, para o streaming da resposta
    for modo, dados in agente.stream(entrada, cfg, stream_mode=["updates", "messages"]):
        if modo == "messages":
            pedaco, meta = dados
            # Só repassa texto gerado pelo modelo (não o resultado das tools)
            if meta.get("langgraph_node") == "model" and not isinstance(pedaco, ToolMessage):
                texto = _texto(pedaco)
                if texto:
                    yield {"tipo": "token", "texto": texto}

        elif modo == "updates":
            for passo in dados.values():
                for msg in (passo or {}).get("messages", []):
                    if isinstance(msg, AIMessage):
                        for chamada in msg.tool_calls:
                            yield {"tipo": "ferramenta", "nome": chamada["name"], "args": chamada["args"]}
                    elif isinstance(msg, ToolMessage) and msg.name == "buscar_no_edital":
                        novas = _paginas(_texto(msg)) - fontes
                        if novas:
                            fontes |= novas
                            yield {"tipo": "fontes", "fontes": sorted(fontes)}

    yield {"tipo": "fim", "conversa_id": conversa_id}


# ---------- Chat no terminal ----------

ICONES = {"buscar_no_edital": "🔍", "dias_ate_prova": "📅", "gerar_cronograma": "🗓️"}


def chat_terminal(caminho_pdf: str) -> None:
    agente = criar_agente(nome_colecao(caminho_pdf))
    conversa_id = str(uuid.uuid4())
    print("🤖 EditalBot (modo agente) pronto! Ele lembra da conversa. Digite 'sair' para encerrar.\n")
    while True:
        try:
            pergunta = input("Você: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if pergunta.lower() in {"sair", "exit", "q"}:
            break
        if not pergunta:
            continue

        escrevendo = False
        fontes: list[int] = []
        for ev in rodar_agente(agente, pergunta, conversa_id):
            if ev["tipo"] == "ferramenta":
                if escrevendo:  # o modelo escreveu algo antes de chamar outra tool
                    print()
                    escrevendo = False
                print(f"   {ICONES.get(ev['nome'], '🔧')} {ev['nome']}({ev['args']})")
            elif ev["tipo"] == "token":
                if not escrevendo:
                    print("\n🤖 ", end="")
                    escrevendo = True
                print(ev["texto"], end="", flush=True)
            elif ev["tipo"] == "fontes":
                fontes = ev["fontes"]
        if fontes:
            print(f"\n   📑 Páginas consultadas: {fontes}")
        print()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python -m app.agent caminho/do/edital.pdf")
    try:
        chat_terminal(sys.argv[1])
    except RuntimeError as erro:
        sys.exit(f"❌ {erro}")
