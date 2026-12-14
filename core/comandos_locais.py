"""Comandos simples resolvidos no próprio notebook, sem gastar o limite do Pro."""
from datetime import datetime
import re
import unicodedata

from config import NOME_USUARIO

DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", " ", texto).strip()


def _hora() -> str:
    agora = datetime.now()
    return f"São {agora.hour}h{agora.minute:02d}, {NOME_USUARIO}."


def _data() -> str:
    hoje = datetime.now()
    return (f"Hoje é {DIAS[hoje.weekday()]}-feira, {hoje.day} de {MESES[hoje.month - 1]}."
            .replace("sábado-feira", "sábado").replace("domingo-feira", "domingo"))


REGRAS = [
    (re.compile(r"\b(que horas|horas sao|hora agora)\b"), _hora),
    (re.compile(r"\b(que dia e hoje|data de hoje|qual a data)\b"), _data),
]


def responder(texto: str) -> str | None:
    """Devolve a resposta se o pedido for um comando local; senão None."""
    t = _normalizar(texto)
    for padrao, acao in REGRAS:
        if padrao.search(t):
            return acao()
    return None
