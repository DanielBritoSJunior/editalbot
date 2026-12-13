"""Fase 3: AGENTE com ferramentas (tools) e memória de conversa.

Diferença para o RAG (rag.py):
- RAG: sempre faz a mesma coisa (busca -> responde).
- Agente: o modelo DECIDE quais ferramentas usar, em que ordem e quantas vezes.

Uso (chat no terminal):
    python -m app.agent data/edital.pdf
"""
import re
import sys
import uuid
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, Field
from pypdf import PdfReader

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
- buscar_no_edital: use SEMPRE que precisar de qualquer informação do CONTEÚDO do edital \
(datas, taxa, cargos, requisitos, disciplinas, número de questões, conteúdo programático). \
Pode chamar várias vezes, com buscas diferentes.
- info_do_edital: dados sobre o ARQUIVO do edital (número de páginas, nome do arquivo). \
Use para essas perguntas em vez de buscar no texto.
- dias_entre_datas: calcula quantos dias faltam até a prova.
- gerar_cronograma: monta um plano de estudos com horas proporcionais ao peso de cada \
disciplina. Antes de usar, busque no edital a data da prova, as disciplinas e o número \
de questões de cada uma.

Regras:
- NUNCA faça contas de datas ou de horas de cabeça: use sempre as ferramentas.
- Se o usuário pedir uma data de início hipotética ("e se eu começasse em 10/01?"), \
passe-a no parâmetro data_inicio das ferramentas.
- Nunca invente informações do edital. Se não encontrar, diga que não encontrou.
- Cite a página de cada informação tirada do edital no formato [p. N].
- Ao apresentar um cronograma, mostre a tabela gerada pela ferramenta.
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


def _periodo(data_prova: str, data_inicio: str | None) -> tuple[date, date, int]:
    """Converte as datas e calcula os dias entre elas. Sem data_inicio, usa hoje."""
    alvo = _ler_data(data_prova)
    inicio = _ler_data(data_inicio) if data_inicio else date.today()
    return inicio, alvo, (alvo - inicio).days


def _arredondar_meia_hora(horas: float) -> float:
    return round(horas * 2) / 2


def _horas(h: float) -> str:
    """3.5 -> '3,5h' (formato brasileiro)."""
    return f"{h:g}h".replace(".", ",")


def _plural(n: int, palavra: str) -> str:
    return f"{n} {palavra}" + ("" if n == 1 else "s")


@tool
def dias_entre_datas(data_prova: str, data_inicio: str | None = None) -> str:
    """Calcula quantos dias faltam até a data da prova.

    Por padrão conta a partir de hoje. Para simular outro ponto de partida
    ("e se eu começasse a estudar em 10/01?"), informe data_inicio.

    Args:
        data_prova: data da prova no formato AAAA-MM-DD (ex: 2027-03-14).
        data_inicio: data de início da contagem, AAAA-MM-DD. Vazio = hoje.
    """
    try:
        inicio, alvo, dias = _periodo(data_prova, data_inicio)
    except ValueError as erro:
        return str(erro)
    referencia = "hoje" if not data_inicio else f"{inicio:%d/%m/%Y}"
    if dias < 0:
        return f"A data {alvo:%d/%m/%Y} é anterior a {referencia} (diferença de {-dias} dias)."
    if dias == 0:
        return f"A prova é no mesmo dia ({referencia})."
    return (
        f"De {referencia} até {alvo:%d/%m/%Y} são {dias} dias "
        f"(cerca de {_plural(dias // 7, 'semana')} e {_plural(dias % 7, 'dia')})."
    )


class Disciplina(BaseModel):
    nome: str = Field(description="Nome da disciplina, como está no edital.")
    questoes: int = Field(
        default=0, ge=0, description="Número de questões dessa disciplina na prova (0 se não souber)."
    )


@tool
def gerar_cronograma(
    data_prova: str,
    disciplinas: list[Disciplina],
    horas_por_dia: float = 2.0,
    data_inicio: str | None = None,
) -> str:
    """Gera um cronograma de estudos com horas proporcionais ao peso de cada disciplina.

    Quanto mais questões a disciplina tem na prova, mais horas ela recebe.
    A última semana é reservada para revisão geral e simulados.

    Args:
        data_prova: data da prova no formato AAAA-MM-DD.
        disciplinas: disciplinas cobradas, cada uma com nome e número de questões (do edital).
        horas_por_dia: horas de estudo por dia (padrão: 2).
        data_inicio: quando começar a estudar, AAAA-MM-DD. Vazio = hoje.
    """
    try:
        inicio, alvo, dias = _periodo(data_prova, data_inicio)
    except ValueError as erro:
        return str(erro)
    disciplinas = [d if isinstance(d, Disciplina) else Disciplina(**d) for d in disciplinas]
    if not disciplinas:
        return "Informe ao menos uma disciplina."
    if dias <= 0:
        return (
            f"A prova ({alvo:%d/%m/%Y}) não é depois da data de início ({inicio:%d/%m/%Y}): "
            "não dá para montar um cronograma. Se quiser simular, informe uma data_inicio anterior."
        )
    if horas_por_dia <= 0:
        return "As horas por dia precisam ser maiores que zero."

    # Reserva a última semana (ou 1/5 do período, se for curto) para revisão
    dias_revisao = 7 if dias >= 21 else max(1, dias // 5)
    dias_estudo = dias - dias_revisao
    horas_estudo = horas_por_dia * dias_estudo

    # Peso = número de questões. Sem essa informação, divide igualmente.
    total_q = sum(d.questoes for d in disciplinas)
    pesos = [d.questoes / total_q if total_q else 1 / len(disciplinas) for d in disciplinas]
    # Toda disciplina recebe pelo menos 3% do tempo, para não ser abandonada
    pesos = [max(p, 0.03) for p in pesos]
    soma = sum(pesos)
    pesos = [p / soma for p in pesos]

    semanas_estudo = dias_estudo / 7
    ordem = sorted(zip(disciplinas, pesos), key=lambda x: x[1], reverse=True)
    linhas = [
        "| Disciplina | Questões | Peso | Horas no total | Horas por semana |",
        "|---|---|---|---|---|",
    ]
    for d, peso in ordem:
        total_h = horas_estudo * peso
        por_semana = _arredondar_meia_hora(total_h / semanas_estudo) if semanas_estudo >= 1 else total_h
        q = str(d.questoes) if total_q else "?"
        linhas.append(f"| {d.nome} | {q} | {peso:.0%} | {total_h:.0f}h | {_horas(por_semana)} |")

    fim_estudo = date.fromordinal(inicio.toordinal() + dias_estudo)
    return (
        f"Cronograma de {inicio:%d/%m/%Y} até a prova em {alvo:%d/%m/%Y} ({dias} dias), "
        f"{_horas(horas_por_dia)} por dia.\n\n"
        f"Fase de estudo: {dias_estudo} dias (~{horas_estudo:.0f}h), "
        f"horas divididas pelo peso de cada disciplina:\n\n"
        + "\n".join(linhas)
        + f"\n\nRevisão final: {dias_revisao} dias a partir de {fim_estudo:%d/%m/%Y} "
        f"(~{horas_por_dia * dias_revisao:.0f}h de revisão geral e simulados)."
    )


def criar_busca(rag: EditalRAG):
    """Cria a tool de busca 'presa' a um edital específico (closure)."""

    @tool
    def buscar_no_edital(consulta: str) -> str:
        """Busca trechos relevantes no edital do concurso.

        Use para qualquer informação do conteúdo do edital: datas (inscrição, prova),
        taxa, cargos, vagas, requisitos, disciplinas, número de questões e
        conteúdo programático. Os trechos vêm com a página no formato [p. N].

        Args:
            consulta: o que procurar, em linguagem natural (ex: "data da prova objetiva").
        """
        docs = rag.buscar(consulta)
        return formatar_contexto(docs) if docs else "Nenhum trecho encontrado no edital."

    return buscar_no_edital


def criar_info(edital_id: str, rag: EditalRAG):
    """Cria a tool com dados do ARQUIVO do edital (metadados), presa a um edital."""

    @tool
    def info_do_edital() -> str:
        """Informa dados sobre o arquivo do edital: número total de páginas e nome do arquivo.

        Use para perguntas como "quantas páginas tem o edital?". Essa informação
        não aparece no texto do edital, então a busca não a encontra.
        """
        caminho = Path(config.DATA_DIR) / f"{edital_id}.pdf"
        if caminho.exists():
            paginas = len(PdfReader(caminho).pages)
            return f"Arquivo: {caminho.name}. Total de páginas: {paginas}."
        # Sem o PDF na pasta data/, usa o que foi salvo no Chroma na ingestão
        meta = rag.db.get(limit=1, include=["metadatas"])["metadatas"]
        if meta and meta[0].get("total_pages"):
            return f"Edital '{edital_id}'. Total de páginas: {meta[0]['total_pages']}."
        return "Não consegui descobrir o número de páginas desse edital."

    return info_do_edital


# ---------- O agente ----------

def criar_agente(edital_id: str, modelo=None):
    rag = EditalRAG(edital_id)
    llm = modelo or ChatGoogleGenerativeAI(model=config.CHAT_MODEL)
    return create_agent(
        model=llm,
        tools=[criar_busca(rag), criar_info(edital_id, rag), dias_entre_datas, gerar_cronograma],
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

ICONES = {
    "buscar_no_edital": "🔍",
    "info_do_edital": "📄",
    "dias_entre_datas": "📅",
    "gerar_cronograma": "🗓️",
}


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
