"""Evals do EditalBot: mede, com perguntas de gabarito conhecido, se o agente acerta.

Para cada caso de evals/casos.json, o script verifica:
  ✔ resposta: o texto contém o que deveria (ex: "67,90")
  ✔ citação:  a resposta cita a página certa do edital
  ✔ ferramentas: o agente usou as ferramentas esperadas (e não usou demais)
  ✔ recusa: em perguntas fora do edital, ele admite que não encontrou (não inventa)

Uso (com o edital já indexado):
    python -m evals.rodar
    python -m evals.rodar --casos evals/casos.json --pausa 5

Gera um relatório em evals/resultados/AAAA-MM-DD_HHMM.md
Atenção: usa a API do Gemini de verdade (gasta um pouco da cota).
"""
import argparse
import json
import re
import sys
import time
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

from app.agent import criar_agente, rodar_agente

PASTA = Path(__file__).parent
FRASES_RECUSA = [
    "nao encontrei", "nao encontra", "nao consta", "nao ha informac", "nao menciona",
    "nao possui essa informac", "nao traz", "nao informa", "nao foi possivel encontrar",
]


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento e sem markdown: '**R$ 67,90**' -> 'r$ 67,90'."""
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return texto.lower().replace("*", "").replace("_", "")


def paginas_citadas(texto: str) -> set[int]:
    citadas = set()
    for grupo in re.findall(r"\[p\.\s*([\d,\se]+)\]", texto):
        citadas |= {int(n) for n in re.findall(r"\d+", grupo)}
    return citadas


def avaliar(caso: dict, resposta: str, ferramentas: list[str]) -> dict[str, bool | None]:
    r = normalizar(resposta)
    checks: dict[str, bool | None] = {}

    if caso.get("deve_recusar"):
        checks["recusa"] = any(f in r for f in FRASES_RECUSA)
    if "deve_conter" in caso:
        # cada grupo é uma lista de alternativas: basta uma delas aparecer
        checks["resposta"] = all(
            any(normalizar(alt) in r for alt in grupo) for grupo in caso["deve_conter"]
        )
    if "paginas" in caso:
        checks["citação"] = bool(paginas_citadas(resposta) & set(caso["paginas"]))
    if "ferramentas" in caso:
        ok = all(f in ferramentas for f in caso["ferramentas"])
        if "max_ferramentas" in caso:
            ok = ok and len(ferramentas) <= caso["max_ferramentas"]
        checks["ferramentas"] = ok
    return checks


def main() -> None:
    parser = argparse.ArgumentParser(description="Roda os evals do EditalBot")
    parser.add_argument("--casos", default=str(PASTA / "casos.json"))
    parser.add_argument("--pausa", type=float, default=4, help="segundos entre casos (limite da API)")
    args = parser.parse_args()

    dados = json.loads(Path(args.casos).read_text(encoding="utf-8"))
    edital_id = dados["edital_id"]
    agente = criar_agente(edital_id)
    resultados = []

    print(f"🧪 Rodando {len(dados['casos'])} casos no edital '{edital_id}'...\n")
    for i, caso in enumerate(dados["casos"]):
        if i:
            time.sleep(args.pausa)
        inicio = time.time()
        texto, ferramentas, erro = "", [], None
        try:
            # conversa nova em cada caso: um não influencia o outro
            for ev in rodar_agente(agente, caso["pergunta"], f"eval-{uuid.uuid4()}"):
                if ev["tipo"] == "token":
                    texto += ev["texto"]
                elif ev["tipo"] == "ferramenta":
                    ferramentas.append(ev["nome"])
        except Exception as e:  # ex.: limite da API
            erro = str(e)
        segundos = time.time() - inicio

        checks = avaliar(caso, texto, ferramentas) if not erro else {"execução": False}
        passou = all(checks.values())
        resultados.append({
            "id": caso["id"], "pergunta": caso["pergunta"], "passou": passou, "checks": checks,
            "ferramentas": ferramentas, "segundos": round(segundos, 1), "resposta": texto, "erro": erro,
        })
        marcas = "  ".join(f"{'✔' if ok else '✘'} {nome}" for nome, ok in checks.items())
        print(f"{'✅' if passou else '❌'} {caso['id']:<22} {segundos:5.1f}s  {marcas}")
        if not passou:
            print(f"      ferramentas: {ferramentas or 'nenhuma'}")
            print(f"      resposta: {(erro or texto)[:200]!r}")

    # ---------- Resumo ----------
    total = len(resultados)
    passaram = sum(r["passou"] for r in resultados)
    por_check: dict[str, list[bool]] = {}
    for r in resultados:
        for nome, ok in r["checks"].items():
            por_check.setdefault(nome, []).append(bool(ok))
    media_s = sum(r["segundos"] for r in resultados) / max(total, 1)
    media_tools = sum(len(r["ferramentas"]) for r in resultados) / max(total, 1)

    print(f"\n📊 Resultado: {passaram}/{total} casos ({passaram / total:.0%})")
    for nome, oks in por_check.items():
        print(f"   {nome:<12} {sum(oks)}/{len(oks)}")
    print(f"   tempo médio: {media_s:.1f}s · ferramentas por pergunta: {media_tools:.1f}")

    # ---------- Relatório em Markdown ----------
    pasta_saida = PASTA / "resultados"
    pasta_saida.mkdir(exist_ok=True)
    agora = datetime.now()
    arquivo = pasta_saida / f"{agora:%Y-%m-%d_%H%M}.md"
    linhas = [
        f"# Evals do EditalBot: {agora:%d/%m/%Y %H:%M}",
        "",
        f"**{passaram}/{total} casos ({passaram / total:.0%})** · tempo médio {media_s:.1f}s · "
        f"{media_tools:.1f} ferramentas por pergunta",
        "",
        "| Caso | Resultado | Checagens | Ferramentas | Tempo |",
        "|---|---|---|---|---|",
    ]
    for r in resultados:
        checagens = ", ".join(f"{'✔' if ok else '✘'} {n}" for n, ok in r["checks"].items())
        linhas.append(
            f"| {r['id']} | {'✅' if r['passou'] else '❌'} | {checagens} | "
            f"{', '.join(r['ferramentas']) or '-'} | {r['segundos']}s |"
        )
    falhas = [r for r in resultados if not r["passou"]]
    if falhas:
        linhas += ["", "## Falhas", ""]
        for r in falhas:
            resposta = (r["erro"] or r["resposta"]).strip().replace("\n", " ")
            linhas += [f"**{r['id']}**: {r['pergunta']}", "", f"> {resposta[:500]}", ""]
    arquivo.write_text("\n".join(linhas), encoding="utf-8")
    print(f"\n📝 Relatório salvo em {arquivo}")

    sys.exit(0 if passaram == total else 1)


if __name__ == "__main__":
    main()
