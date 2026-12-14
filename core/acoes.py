"""Regra de confirmação das ações (decidida com o Gustavo na Fase 4, revisão 2).

- Só pedem "confirma": apagar (mandar para a lixeira) e enviar e-mail.
- Todo o resto (tocar música, abrir, fechar, volume, mover, desligar...) executa na hora e avisa.
- A confirmação é conferida aqui, pelo que ELE falou ou digitou; nunca pelo Claude,
  nem por texto de e-mail ou página.
- Nível 3 (senhas, bancos, formatar, apagar de vez, WhatsApp) fica bloqueado em notebook.py.
"""
import re
import time
from collections.abc import Callable

SEMPRE_CONFIRMA = {"lixeira", "email", "habilidade"}
# Só uma resposta curta conta como "confirma" (frase inteira). "Manda pro João em vez da Maria"
# NÃO confirma: vira um pedido novo e cancela o pendente.
CONFIRMA = re.compile(
    r"(jarvis )?(sim |ok |isso )?(confirma|confirmo|confirmado|sim|pode|ok|beleza|isso|isso mesmo|"
    r"pode (mandar|enviar|apagar|deletar|ir)|manda|envia|apaga|manda ver|faz isso|pode sim)( jarvis)?")
# Instalar habilidade exige a palavra "confirma": "sim" ou "ok" não bastam.
CONFIRMA_FORTE = re.compile(r"(jarvis )?(confirma|confirmo|confirmado)( jarvis)?")
NEGA = re.compile(r"\b(nao|cancel[ae]r?|deixa pra la|esquece|nem)\b")
VALIDADE_PENDENTE = 120  # segundos

_pendente: tuple[float, str, Callable[[], str]] | None = None
_nota: str = ""
_tipo: str = ""


def confirma(texto: str) -> bool:
    padrao = CONFIRMA_FORTE if _tipo == "habilidade" else CONFIRMA
    return bool(padrao.fullmatch(texto))


def executar_ou_pedir(tipo: str, descricao: str, funcao: Callable[[], str]) -> str:
    """Executa na hora, exceto apagar e enviar e-mail, que ficam esperando o 'confirma'."""
    global _pendente, _tipo
    if tipo not in SEMPRE_CONFIRMA:
        return funcao()
    _tipo = tipo
    _pendente = (time.monotonic(), descricao, funcao)
    return (f"AINDA NÃO FEITO, precisa de confirmação: {descricao}. Diga ao usuário exatamente o que "
            "vai fazer (num e-mail, leia destinatário, assunto e o texto) e pergunte se ele confirma. "
            "Não chame a ferramenta de novo: o sistema executa sozinho quando ele disser 'confirma'.")


def tem_pendente() -> bool:
    global _pendente
    if _pendente and time.monotonic() - _pendente[0] > VALIDADE_PENDENTE:
        _pendente = None
    return _pendente is not None


def confirmar() -> str:
    """Executa a ação pendente (ele disse 'confirma'). Devolve a frase do resultado."""
    global _pendente, _nota
    if not tem_pendente():
        return "Não há nada esperando confirmação."
    _, descricao, funcao = _pendente
    _pendente = None
    try:
        resultado = funcao()
    except Exception as erro:  # nunca derrubar o Jarvis por causa de uma ação
        resultado = f"Não consegui: {erro}"
    _nota = f"O usuário confirmou e o sistema executou: {descricao}. Resultado: {resultado}"
    return resultado


def cancelar() -> str:
    global _pendente, _nota
    if _pendente:
        _nota = (f"O usuário NÃO confirmou, ação cancelada: {_pendente[1]}. "
                 "Se ele pediu uma mudança, faça a nova versão e chame a ferramenta de novo.")
    _pendente = None
    return "Cancelado."


def tirar_nota() -> str:
    """Recado para o Claude saber o que aconteceu com a última ação pendente."""
    global _nota
    nota, _nota = _nota, ""
    return nota
