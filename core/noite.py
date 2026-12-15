"""Modo noite: "boa noite, Jarvis" apaga a tela e deixa o Jarvis só escutando; "bom dia" (ou "E aí, Jarvis")
acorda tudo e faz o briefing.

- A tela apaga pelo Windows (WM_SYSCOMMAND/SC_MONITORPOWER): não suspende, não bloqueia, o Jarvis segue rodando.
- O estado fica no SQLite (ajustes.modo_noite): se o notebook reiniciar de noite, o Jarvis volta dormindo.
- Cada noite vira uma linha na tabela sono (dormiu, acordou).
- À noite só toca lembrete que for alarme ("me acorda", "alarme", "despertar"); os outros lembretes, as rotinas
  e os avisos do PC esperam o "bom dia". Água não fala à noite.
"""
import ctypes
import re
import threading
from datetime import datetime, timedelta

import config
import memoria

# "boa noite, Jarvis", "Jarvis, boa noite, até amanhã", "vou dormir, Jarvis", "pode ir dormir"
_EXTRAS = r"(?: (?:jarvis|chefe|ate amanha|durma bem|dorme bem|obrigado|valeu|tchau|e|ai|ok|bom|ja|eu|to|estou|indo))*"
DORMIR = re.compile(r"(?:(?:jarvis|ok|e|ai) )*(?:boa noite|vou dormir|vou deitar|to indo dormir|estou indo dormir|"
                    r"pode ir dormir|pode dormir|vai dormir|modo noite)" + _EXTRAS)
ACORDAR = re.compile(r"\bbom dia\b")
E_AI = re.compile(r"(?:e )?ai jarvis|jarvis e ai|e ai")
ALARME = re.compile(r"\b(alarme|despert|me acord|acordar)", re.IGNORECASE)
SONO_PERGUNTA = re.compile(r"\b(que horas|quando|a que horas)\b.*\b(dormi|deitei|acordei)\b|"
                           r"\bquanto (tempo )?(eu )?dormi\b|\bminhas? (noites?|horas de sono)\b")

_WM_SYSCOMMAND, _SC_MONITORPOWER, _HWND_BROADCAST = 0x0112, 0xF170, 0xFFFF
_trava = threading.Lock()
_guardados: list[tuple[str, str]] = []   # avisos e rotinas que esperam o "bom dia"


# Estado ---------------------------------------------------------------------

def dormindo() -> bool:
    linhas, _ = memoria._executar("SELECT valor FROM ajustes WHERE chave = 'modo_noite'")
    return bool(linhas) and linhas[0][0] == "1"


def entrar(agora: datetime | None = None) -> None:
    agora = agora or datetime.now()
    if dormindo():
        return
    memoria._executar("INSERT OR REPLACE INTO ajustes (chave, valor) VALUES ('modo_noite', '1')")
    memoria._executar("INSERT INTO sono (dormiu) VALUES (?)", agora.isoformat(timespec="minutes"))


def sair(agora: datetime | None = None) -> None:
    agora = agora or datetime.now()
    memoria._executar("INSERT OR REPLACE INTO ajustes (chave, valor) VALUES ('modo_noite', '0')")
    memoria._executar("UPDATE sono SET acordou = ? WHERE id = (SELECT MAX(id) FROM sono) AND acordou IS NULL",
                      agora.isoformat(timespec="minutes"))


def pediu_dormir(norm: str) -> bool:
    return bool(DORMIR.fullmatch(norm))


def pediu_acordar(norm: str) -> bool:
    """Só vale no modo noite: "bom dia" em qualquer frase, ou só "E aí, Jarvis"."""
    return bool(ACORDAR.search(norm) or E_AI.fullmatch(norm))


# Avisos que esperam o dia ---------------------------------------------------

def deixar_para_manha(evento: str, texto: str) -> bool:
    """Durante a noite: True = guardado para depois do "bom dia" (não fale agora)."""
    if not dormindo() or evento not in ("aviso", "rotina"):
        return False
    if evento == "aviso" and ALARME.search(texto):
        return False  # alarme pedido de propósito: toca
    with _trava:
        _guardados.append((evento, texto))
    return True


def pegar_guardados() -> list[tuple[str, str]]:
    with _trava:
        lista = list(_guardados)
        _guardados.clear()
    return lista


# Tela -------------------------------------------------------------------------

def apagar_tela() -> None:
    """Desliga o monitor (como o Windows faz sozinho depois de um tempo). Qualquer tecla ou mouse liga de volta."""
    try:
        # PostMessage não trava se algum programa estiver sem responder
        ctypes.windll.user32.PostMessageW(_HWND_BROADCAST, _WM_SYSCOMMAND, _SC_MONITORPOWER, 2)
    except (AttributeError, OSError) as erro:
        print(f"[noite] não consegui apagar a tela: {erro}")


def ligar_tela() -> None:
    try:
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        user32.PostMessageW(_HWND_BROADCAST, _WM_SYSCOMMAND, _SC_MONITORPOWER, -1)
        user32.mouse_event(0x0001, 1, 0, 0, 0)    # um "toque" de 1 pixel no mouse: é o que o Windows
        user32.mouse_event(0x0001, -1, 0, 0, 0)   # entende como "tem gente aqui"
        kernel32.SetThreadExecutionState(0x00000002)  # ES_DISPLAY_REQUIRED, uma vez
    except (AttributeError, OSError) as erro:
        print(f"[noite] não consegui ligar a tela: {erro}")


# Falas ----------------------------------------------------------------------

def _amanha(agora: datetime) -> datetime:
    """Depois da meia-noite (até as 5h), "amanhã" é o dia que já começou."""
    return agora if agora.hour < 5 else agora + timedelta(days=1)


def despedida(agora: datetime | None = None) -> str:
    agora = agora or datetime.now()
    chefe = config.NOME_USUARIO
    frase = f"Boa noite, {chefe}. Durma bem."
    try:
        import google_conta
        ev = google_conta.primeiro_do_dia(_amanha(agora).date())
        if ev:
            quando = "às " + _hora("2000-01-01T" + ev["hora"]) if ev["hora"] != "dia todo" else "o dia todo"
            frase = f"Boa noite, {chefe}. Amanhã tem {ev['titulo']}, {quando}. Durma bem."
    except Exception as erro:  # sem Google, só a despedida
        print(f"[noite] agenda: {type(erro).__name__}")
    return frase


def _hora(iso: str) -> str:
    d = datetime.fromisoformat(iso)
    return f"{d.hour}h{d.minute:02d}" if d.minute else f"{d.hour}h"


def _duracao(de: str, ate: str) -> str:
    minutos = int((datetime.fromisoformat(ate) - datetime.fromisoformat(de)).total_seconds() // 60)
    h, m = divmod(minutos, 60)
    return f"{h} horas" + (f" e {m} minutos" if m else "") if h else f"{m} minutos"


def _dia(iso: str, hoje, noite_de: bool = False) -> str:
    """noite_de: quem dorme à 0h20 dormiu "ontem" (a noite conta para o dia anterior até as 6h)."""
    d = (datetime.fromisoformat(iso) - timedelta(hours=6 if noite_de else 0)).date()
    n = (hoje - d).days
    return {0: "hoje", 1: "ontem", 2: "anteontem"}.get(n) or f"dia {d.day:02d}/{d.month:02d}"


def historico(noites: int = 1, agora: datetime | None = None) -> str:
    agora = agora or datetime.now()
    linhas, _ = memoria._executar("SELECT dormiu, acordou FROM sono ORDER BY id DESC LIMIT ?", max(1, min(noites, 14)))
    if not linhas:
        return 'Ainda não tenho nenhuma noite anotada. Ela começa quando o senhor diz "boa noite, Jarvis".'
    partes = []
    for dormiu, acordou in linhas:
        if acordou:
            outro_dia = _dia(acordou, agora.date()) not in ("hoje", _dia(dormiu, agora.date(), True))
            partes.append(f"{_dia(dormiu, agora.date(), True)} o senhor foi dormir às {_hora(dormiu)} e acordou "
                          f"{_dia(acordou, agora.date()) + ' ' if outro_dia else ''}às {_hora(acordou)}, "
                          f"{_duracao(dormiu, acordou)} de descanso")
        else:
            partes.append(f"{_dia(dormiu, agora.date(), True)} o senhor foi dormir às {_hora(dormiu)} e ainda não disse bom dia")
    texto = "; ".join(partes)
    return texto[0].upper() + texto[1:] + "."
