"""Limites de uso por visitante (IP), para o demo público não esgotar a cota do Gemini.

Cada IP pode fazer no máximo N ações dentro de uma janela de tempo.
Fica na memória: reiniciou o servidor, os contadores zeram (suficiente para um demo).
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


def ip_do_visitante(request: Request) -> str:
    # Atrás de um proxy (Hugging Face, Render...), o IP real vem neste cabeçalho
    encaminhado = request.headers.get("x-forwarded-for")
    if encaminhado:
        return encaminhado.split(",")[0].strip()
    return request.client.host if request.client else "desconhecido"


class LimitadorPorIP:
    def __init__(self, maximo: int, janela_segundos: int, acao: str):
        self.maximo = maximo  # 0 = sem limite
        self.janela = janela_segundos
        self.acao = acao
        self._historico: dict[str, deque[float]] = defaultdict(deque)
        self._trava = threading.Lock()  # rotas rodam em threads diferentes

    def verificar(self, request: Request) -> None:
        """Registra a ação do visitante ou lança HTTP 429 se ele passou do limite."""
        if self.maximo <= 0:
            return
        ip = ip_do_visitante(request)
        agora = time.time()
        with self._trava:
            fila = self._historico[ip]
            while fila and fila[0] <= agora - self.janela:  # descarta ações antigas
                fila.popleft()
            if len(fila) >= self.maximo:
                espera = int(fila[0] + self.janela - agora) + 1
                raise HTTPException(
                    429,
                    f"Limite do demo atingido: {self.maximo} {self.acao}. "
                    f"Tente de novo em {_tempo(espera)}.",
                )
            fila.append(agora)


def _tempo(segundos: int) -> str:
    if segundos < 60:
        return f"{segundos} segundos"
    minutos = segundos // 60
    if minutos < 60:
        return f"{minutos} minuto{'s' if minutos > 1 else ''}"
    horas = minutos // 60
    return f"{horas} hora{'s' if horas > 1 else ''}"
