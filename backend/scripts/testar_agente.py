"""Chat no terminal com o AGENTE, passando pela API (rota POST /agente).

Com a API rodando (uvicorn app.main:app --reload), em outro terminal:
    python scripts/testar_agente.py edital

Mantém o conversa_id entre as perguntas, então o agente lembra da conversa.
"""
import json
import sys

import httpx

URL = "http://localhost:8000/agente"
ICONES = {
    "buscar_no_edital": "🔍",
    "info_do_edital": "📄",
    "dias_entre_datas": "📅",
    "gerar_cronograma": "🗓️",
}

if len(sys.argv) != 2:
    sys.exit("Uso: python scripts/testar_agente.py <edital_id>")

edital_id = sys.argv[1]
conversa_id = None
print("🤖 Agente pronto! Digite 'sair' para encerrar.\n")

while True:
    try:
        pergunta = input("Você: ").strip()
    except (EOFError, KeyboardInterrupt):
        break
    if pergunta.lower() in {"sair", "exit", "q"}:
        break
    if not pergunta:
        continue

    corpo = {"edital_id": edital_id, "pergunta": pergunta, "conversa_id": conversa_id}
    escrevendo = False
    with httpx.stream("POST", URL, json=corpo, timeout=180) as resposta:
        if resposta.status_code != 200:
            resposta.read()
            print(f"❌ Erro {resposta.status_code}: {resposta.text}\n")
            continue
        for linha in resposta.iter_lines():
            if not linha.startswith("data: "):
                continue
            ev = json.loads(linha[len("data: "):])
            if ev["tipo"] == "ferramenta":
                if escrevendo:
                    print()
                    escrevendo = False
                print(f"   {ICONES.get(ev['nome'], '🔧')} {ev['nome']}({ev['args']})")
            elif ev["tipo"] == "fontes":
                print(f"   📑 Páginas: {ev['fontes']}")
            elif ev["tipo"] == "token":
                if not escrevendo:
                    print("\n🤖 ", end="")
                    escrevendo = True
                print(ev["texto"], end="", flush=True)
            elif ev["tipo"] == "erro":
                print(f"\n❌ {ev['mensagem']}")
            elif ev["tipo"] == "fim":
                conversa_id = ev["conversa_id"]  # guarda para a próxima pergunta
    print("\n")
