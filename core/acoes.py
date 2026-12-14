"""Regra de confirmação das ações (decidida com o Gustavo na Fase 4).

- Ordem direta dele ("apaga o arquivo X", "abre o Chrome"): executa na hora e avisa.
- Ação que o Claude decidiu sozinho, sem a ordem com essas palavras: fica pendente e o
  Jarvis pergunta. Só executa quando ELE disser "confirma". Quem confere é este arquivo,
  a partir do que ele falou ou digitou; nunca o Claude, nem texto de e-mail ou página.
- Nível 3 (senhas, bancos, formatar, apagar de vez, WhatsApp) fica bloqueado em notebook.py.
"""
import re
import time
from collections.abc import Callable

# Tipo de ação -> palavras que contam como ordem direta (texto já normalizado, sem acento)
ORDENS = {
    "abrir": r"\b(abr[aei]r?|abre|inici[ae]r?|executa|roda|liga o|liga a)\b",
    "fechar": r"\b(fech[ae]r?|encerr[ae]r?|mata)\b",
    "volume": r"\b(volume|aument[ae]r?|abaix[ae]r?|diminu[ia]r?|sobe|baixa|mut[ae]r?|mudo|silenci[ae]r?|som)\b",
    "bloquear": r"\b(bloque(ia|ar|ie)|trav[ae]r?|tranc[ae]r?)\b",
    "mover": r"\b(mov[ae]r?|move|renome(ia|ar|ie)|muda o nome|transfer[ae]r?)\b",
    "lixeira": r"\b(apag[ae]r?|apague|delet[ae]r?|exclu[ia]r?|exclui|remov[ae]r?|lixeira)\b",
    "musica": r"\b(toc[ae]r?|toque|bot[ae]r?|poe|pause|paus[ae]r?|continu[ae]r?|volta|proxima|pul[ae]r?|"
              r"anterior|aleatori[oa]|spotify|musica|playlist|album|som|volume|passa)\b",
    "desligar":r"\b(deslig[ae]r?|desligue)\b.*\b(notebook|note|computador|maquina)\b",
    "reiniciar": r"\b(reinici[ae]r?|reinicie)\b.*\b(notebook|note|computador|maquina)\b",
}
CONFIRMA = re.compile(r"\b(confirm[ao]|confirmado|sim|pode|manda ver|faz isso|ok|beleza|isso)\b")
NEGA = re.compile(r"\b(nao|cancel[ae]r?|deixa pra la|esquece|nem)\b")
VALIDADE_PENDENTE = 90  # segundos

_ordens_da_vez: set[str] = set()
_pendente: tuple[float, str, Callable[[], str]] | None = None
_nota: str = ""


def nova_fala(texto_normalizado: str) -> None:
    """Chamado a cada pedido do usuário: anota quais ações ele mandou fazer diretamente."""
    global _ordens_da_vez
    _ordens_da_vez = {tipo for tipo, padrao in ORDENS.items() if re.search(padrao, texto_normalizado)}


def executar_ou_pedir(tipo: str, descricao: str, funcao: Callable[[], str]) -> str:
    """Executa se for ordem direta; senão deixa pendente e devolve a instrução de perguntar."""
    global _pendente
    if tipo in _ordens_da_vez:
        return funcao()
    _pendente = (time.monotonic(), descricao, funcao)
    return (f"AINDA NÃO FEITO, precisa de confirmação: {descricao}. Diga ao usuário em uma frase "
            "exatamente o que vai fazer e pergunte se ele confirma. Não chame a ferramenta de novo: "
            "o sistema executa sozinho quando ele disser 'confirma'.")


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
        _nota = f"O usuário NÃO confirmou, ação cancelada: {_pendente[1]}."
    _pendente = None
    return "Cancelado."


def tirar_nota() -> str:
    """Recado para o Claude saber o que aconteceu com a última ação pendente."""
    global _nota
    nota, _nota = _nota, ""
    return nota
