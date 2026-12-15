"""Lembrete de água insistente. Tudo local: nenhuma frase passa pelo Claude.

Só avisa dentro do horário e com ele ativo (mouse ou teclado no notebook ou no GU). Insiste a cada
2 min até ele dizer que bebeu. "Já vou" dá 5 min; "modo foco" pausa 1 h; só desliga de vez se ele
pedir "desliga os lembretes de água".
"""
import random
import re
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta

import config
import memoria
import noite

FRASES = {
    "mordomo": [
        ["hora de beber água."],
        ["a água continua esperando.", "o copo mandou perguntar do senhor."],
        ["insisto, com todo o respeito: água.", "eu posso fazer isso o dia inteiro. Seus rins, não."],
        ["isso já virou um caso de saúde pública.", "começo a suspeitar que o senhor é um cacto."],
        ["estou a um passo de redigir um comunicado oficial. Beba a água.",
         "nem as plantas da casa aguentam tanto. Água, agora."],
    ],
    "gentil": [
        ["hora de beber água."],
        ["só lembrando da água."],
        ["um gole agora cairia bem."],
        ["não esquece da sua água, por favor."],
    ],
}

_N = r"(\d{1,2})"
_EXTENSO = {"quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10,
            "onze": 11, "doze": 12}
_ANTES = r"(?:jarvis )?(?:(?:sim|ok|ta|pronto|ai|beleza|eu) )*"
_DEPOIS = r"(?: (?:sim|chefe|jarvis|obrigado|valeu|agora|a agua|agua|um copo|um copo de agua|o copo))*"
BEBI_SEMPRE = re.compile(_ANTES + r"(?:ja )?(?:bebi|tomei)(?: um copo)?(?: de)? agua(?: jarvis)?|"
                         + _ANTES + r"(?:ja )?bebi" + _DEPOIS)
BEBI_PENDENTE = re.compile(_ANTES + r"(?:ja )?(?:bebi|tomei|pronto|feito)" + _DEPOIS + r"|(?:jarvis )?pronto")
# Frase inteira: "depois me manda um e-mail" é outro pedido, não adiamento
_ADIA = (r"(?:ja vou|daqui a pouco|daqui ha pouco|mais tarde|depois|pera|espera|perai|um minuto|um instante|"
         r"ja ja|agora nao|to indo|estou indo|eu bebo|bebo)")
ADIAR = re.compile(_ANTES + _ADIA + r"(?: (?:" + _ADIA + r"|ai|so|um pouco|chefe|jarvis|calma))*")
FOCO = re.compile(r"\b(para de me encher|pare de me encher|modo foco)\b")
DESLIGAR = re.compile(r"\b(desliga|desligue|desativa|cancela)\b.*\blembretes? d[ea] agua\b")
LIGAR = re.compile(r"\b(liga|ligue|ativa|volta|retoma)\b.*\blembretes? d[ea] agua\b")
QUANTOS = re.compile(r"\bquant[oa]s (copos?( de agua)?|aguas?)\b.*\b(bebi|tomei)\b|\bquanta agua\b")
META = re.compile(r"\bmeta\b.*?\b(?:de|para|pra|e|em) (\d{1,2}|" + "|".join(_EXTENSO) + r") copos?\b")

_trava = threading.RLock()
_proximo: datetime | None = None
_nivel = 0            # quantos avisos sem confirmação (0 = nada pendente)
_pausado_ate = datetime.min
_ultima_frase = ""


def _ajuste(chave: str, padrao: str) -> str:
    linhas, _ = memoria._executar("SELECT valor FROM ajustes WHERE chave = ?", chave)
    return linhas[0][0] if linhas else padrao


def _gravar(chave: str, valor: str) -> None:
    memoria._executar("INSERT OR REPLACE INTO ajustes (chave, valor) VALUES (?, ?)", chave, valor)


def copos_hoje(agora: datetime | None = None) -> int:
    dia = (agora or datetime.now()).date().isoformat()
    linhas, _ = memoria._executar("SELECT COUNT(*) FROM agua WHERE substr(quando, 1, 10) = ?", dia)
    return linhas[0][0]


def meta() -> int:
    return int(_ajuste("agua_meta", str(config.AGUA_META)))


def ligado() -> bool:
    return config.AGUA_LIGADA and _ajuste("agua_ligada", "1") == "1"


def pendente() -> bool:
    return _nivel > 0


def _no_horario(agora: datetime) -> bool:
    return config.AGUA_INICIO <= f"{agora:%H:%M}" < config.AGUA_FIM


def devido(ativo: bool, agora: datetime | None = None) -> bool:
    """Está na hora de falar? Também arma ou zera o relógio conforme o horário."""
    global _proximo, _nivel
    agora = agora or datetime.now()
    with _trava:
        if not ligado() or not _no_horario(agora) or noite.dormindo():
            _proximo, _nivel = None, 0  # no "bom dia" o relógio recomeça do zero
            return False
        if _proximo is None:
            _proximo = agora + timedelta(minutes=config.AGUA_INTERVALO)
        return ativo and agora >= _proximo and agora >= _pausado_ate


def avisar(agora: datetime | None = None) -> str | None:
    """A frase do aviso (ou None se deixou de ser hora). Já marca a próxima insistência."""
    global _proximo, _nivel, _ultima_frase
    agora = agora or datetime.now()
    with _trava:
        if not devido(True, agora):
            return None
        lista = FRASES.get(config.AGUA_TOM, FRASES["mordomo"])
        opcoes = lista[min(_nivel, len(lista) - 1)]
        _ultima_frase = random.choice([f for f in opcoes if f != _ultima_frase] or opcoes)
        _nivel += 1
        _proximo = agora + timedelta(minutes=config.AGUA_INSISTIR)
        return f"{config.NOME_USUARIO.capitalize()}, {_ultima_frase}"


def responder(norm: str, agora: datetime | None = None) -> str | None:
    """Trata o que ele disse (texto sem acento). None = não era sobre água."""
    global _proximo, _nivel, _pausado_ate
    agora = agora or datetime.now()
    chefe = config.NOME_USUARIO
    with _trava:
        if DESLIGAR.search(norm):
            _gravar("agua_ligada", "0")
            _nivel = 0
            return f"Lembretes de água desligados, {chefe}. Só voltam se o senhor pedir."
        if LIGAR.search(norm):
            _gravar("agua_ligada", "1")
            _proximo = None
            return f"Lembretes de água de volta, {chefe}."
        if FOCO.search(norm):
            _pausado_ate = agora + timedelta(hours=1)
            _proximo, _nivel = _pausado_ate, 0
            return f"Modo foco, {chefe}. Volto a falar de água às {_pausado_ate:%H:%M}."
        if (m := META.search(norm)):
            n = int(_EXTENSO.get(m.group(1), 0) or m.group(1))
            if not 1 <= n <= 20:
                return "A meta precisa ficar entre um e vinte copos."
            _gravar("agua_meta", str(n))
            return f"Meta de {n} copos por dia anotada, {chefe}."
        if QUANTOS.search(norm):
            n = copos_hoje(agora)
            return f"Hoje foram {n} {'copo' if n == 1 else 'copos'}, de uma meta de {meta()}, {chefe}."
        if BEBI_SEMPRE.fullmatch(norm) or (pendente() and BEBI_PENDENTE.fullmatch(norm)):
            memoria._executar("INSERT INTO agua (quando) VALUES (?)", agora.isoformat(timespec="seconds"))
            _nivel, _proximo = 0, agora + timedelta(minutes=config.AGUA_INTERVALO)
            n, alvo = copos_hoje(agora), meta()
            fim = " Meta do dia cumprida, estou quase emocionado." if n == alvo else ""
            return f"Obrigado, {chefe}. {n} de {alvo} copos hoje.{fim}"
        if pendente() and ADIAR.fullmatch(norm):
            _proximo = agora + timedelta(minutes=config.AGUA_ADIAR)
            return f"Pois bem, {config.AGUA_ADIAR} minutos. Depois eu volto."
    return None


def _ocioso_notebook() -> float:
    import ctypes

    class Ultima(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    u = Ultima(ctypes.sizeof(Ultima), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(u))
    return ((ctypes.windll.kernel32.GetTickCount() - u.dwTime) & 0xFFFFFFFF) / 1000


def ativo() -> bool:
    """Mexeu no mouse ou teclado do notebook ou do GU nos últimos minutos."""
    limite = config.AGUA_ATIVO * 60
    if _ocioso_notebook() < limite:
        return True
    import pc
    ocioso = (pc.dados("/status") or {}).get("ocioso_s")
    return ocioso is not None and ocioso < limite


def iniciar_relogio(avisar_recado: Callable[[str, str], None]) -> None:
    """Thread leve: quando for hora, manda o recado "agua"; quem recebe chama avisar()."""
    def rodar() -> None:
        while True:
            try:
                # primeiro vê o relógio; só pergunta se ele está ativo quando já é hora
                if devido(True) and ativo():
                    avisar_recado("agua", "")
            except Exception as erro:
                print(f"[agua] {type(erro).__name__}: {erro}")
            time.sleep(20)

    threading.Thread(target=rodar, daemon=True).start()
