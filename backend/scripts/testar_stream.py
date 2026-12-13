"""Cliente simples para ver o streaming da API funcionando.

Com a API rodando (uvicorn app.main:app --reload), em outro terminal:
    python scripts/testar_stream.py edital "Quando é a prova?"
"""
import json
import sys

import httpx

URL = "http://localhost:8000/chat/stream"

if len(sys.argv) != 3:
    sys.exit('Uso: python scripts/testar_stream.py <edital_id> "<pergunta>"')

edital_id, pergunta = sys.argv[1], sys.argv[2]

with httpx.stream(
    "POST", URL, json={"edital_id": edital_id, "pergunta": pergunta}, timeout=120
) as resposta:
    if resposta.status_code != 200:
        resposta.read()
        sys.exit(f"❌ Erro {resposta.status_code}: {resposta.text}")

    for linha in resposta.iter_lines():
        if not linha.startswith("data: "):
            continue
        evento = json.loads(linha[len("data: "):])
        if evento["tipo"] == "fontes":
            print(f"📑 Fontes: {evento['fontes']}\n🤖 ", end="", flush=True)
        elif evento["tipo"] == "token":
            print(evento["texto"], end="", flush=True)
        elif evento["tipo"] == "erro":
            print(f"\n❌ {evento['mensagem']}")
        elif evento["tipo"] == "fim":
            print()
