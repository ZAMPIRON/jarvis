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
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", texto)).strip()


def _hora() -> str:
    agora = datetime.now()
    return f"São {agora.hour}h{agora.minute:02d}, {NOME_USUARIO}."


def _data() -> str:
    hoje = datetime.now()
    return (f"Hoje é {DIAS[hoje.weekday()]}-feira, {hoje.day} de {MESES[hoje.month - 1]}."
            .replace("sábado-feira", "sábado").replace("domingo-feira", "domingo"))


def _prazos(t: str) -> str:
    import ajudante
    if "proxima semana" in t:
        dias = ajudante.dias_ate_domingo() + 7
    elif "semana" in t:
        dias = ajudante.dias_ate_domingo()
    elif "amanha" in t:
        dias = 2
    elif "hoje" in t:
        dias = 1
    else:
        dias = 7
    return ajudante.texto_periodo(dias)


def _sono(t: str) -> str:
    import noite
    return noite.historico(7 if re.search(r"\b(semana|noites)\b", t) else 1)


def _uso(t: str) -> str:
    import uso_ia
    return uso_ia.texto_falado()


REGRAS = [
    # antes do relógio: "que horas eu dormi ontem?" não é "que horas são"
    (re.compile(r"\b(que horas|quando|a que horas)\b.*\b(dormi|deitei|acordei)\b|\bquanto (tempo )?(eu )?dormi\b"), _sono),
    (re.compile(r"\b(que horas|horas sao|hora agora)\b"), _hora),
    (re.compile(r"\b(que dia e hoje|data de hoje|qual a data)\b"), _data),
    # "quais prazos eu tenho esta semana?" (só pergunta: o Ajudante é só leitura)
    (re.compile(r"^(?:jarvis )?(?:quais|que|tem|tenho|e os|me fala|me diz|fala|diz|lista)\b.*\bprazos?\b"), _prazos),
    (re.compile(r"\b(limite do (pro|claude|plano)|quantos tokens|gasto de tokens|uso do claude)\b"), _uso),
]


def responder(texto: str) -> str | None:
    """Devolve a resposta se o pedido for um comando local; senão None."""
    t = _normalizar(texto)
    for padrao, acao in REGRAS:
        if padrao.search(t):
            return acao(t) if acao in (_prazos, _uso, _sono) else acao()
    return None
