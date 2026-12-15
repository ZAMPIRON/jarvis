"""Memória de longo prazo, lembretes e rotinas (Fase 7), num SQLite local em dados/jarvis.db.

- Só grava se o GUSTAVO pediu (palavras nas últimas falas dele): e-mail ou página não planta memória.
- Nunca guarda senha, cartão, banco ou Pix.
- "Esquecer" e "cancelar" só desativam o registro.
"""
import os
import re
import sqlite3
import threading
import time
import unicodedata
from collections import deque
from collections.abc import Callable
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import config

BANCO = Path(os.getenv("JARVIS_BANCO", config.RAIZ / "dados" / "jarvis.db"))
DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
ATRASO_ROTINA = timedelta(hours=2)  # Jarvis desligado na hora: ainda roda se ligar até 2 h depois

SENSIVEL = re.compile(r"senha|password|\bpin\b|cartao|cvv|conta bancaria|banco|agencia e conta|"
                      r"chave pix|\bpix\b|token|\d(?:[ .-]?\d){12,}")
PEDIU = {
    "memoria": re.compile(r"\b(lembr\w*|anot\w*|guard\w*|memoriz\w*|grav[ae]\w*|nao esquec\w*)\b"),
    "lembrete": re.compile(r"\b(lembr\w*|avis\w*|alarme|acord\w*|me cham\w*)\b"),
    "rotina": re.compile(r"\b(toda|todo|todas|todos|rotina|sempre|cada|diariamente)\b"),
}
_falas: deque[str] = deque(maxlen=3)  # o que ele disse por último (inclui a resposta a "que horas?")


def _sem_acento(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


def ouviu(texto: str) -> None:
    _falas.append(_sem_acento(texto))


def esquecer_falas() -> None:
    """Antes de rodar uma rotina: ela não pode criar memória, lembrete nem outra rotina."""
    _falas.clear()


def _checar(tipo: str, texto: str) -> None:
    if not any(PEDIU[tipo].search(f) for f in _falas):
        raise PermissionError("o usuário não pediu isso com as palavras dele")
    if SENSIVEL.search(_sem_acento(texto)):
        raise PermissionError("não guardo senhas, cartões nem dados bancários")


def _banco() -> sqlite3.Connection:
    BANCO.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(BANCO, timeout=10)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS memorias (id INTEGER PRIMARY KEY, texto TEXT, criado TEXT, ativo INT DEFAULT 1);
        CREATE TABLE IF NOT EXISTS lembretes (id INTEGER PRIMARY KEY, quando TEXT, texto TEXT, ativo INT DEFAULT 1);
        CREATE TABLE IF NOT EXISTS rotinas (id INTEGER PRIMARY KEY, dias TEXT, hora TEXT, pedido TEXT,
                                            ultima TEXT DEFAULT '', ativo INT DEFAULT 1);
        CREATE TABLE IF NOT EXISTS agua (id INTEGER PRIMARY KEY, quando TEXT);
        CREATE TABLE IF NOT EXISTS ajustes (chave TEXT PRIMARY KEY, valor TEXT);
        CREATE TABLE IF NOT EXISTS uso_ia (id INTEGER PRIMARY KEY, quando TEXT, ia TEXT, origem TEXT,
                                           entrada INT, cache_lida INT, cache_criada INT, saida INT);
        CREATE TABLE IF NOT EXISTS sono (id INTEGER PRIMARY KEY, dormiu TEXT, acordou TEXT);
        CREATE TABLE IF NOT EXISTS limite_ia (tipo TEXT PRIMARY KEY, utilizacao REAL, reseta INT, quando TEXT);
    """)
    return con


def _executar(sql: str, *params) -> tuple[list[tuple], int]:
    with closing(_banco()) as con, con:
        cur = con.execute(sql, params)
        return cur.fetchall(), cur.lastrowid or cur.rowcount


# Memórias ------------------------------------------------------------------

def lembrar(texto: str) -> str:
    _checar("memoria", texto)
    _, n = _executar("INSERT INTO memorias (texto, criado) VALUES (?, ?)",
                     texto.strip()[:500], datetime.now().isoformat(timespec="minutes"))
    return f"Guardado (memória {n})."


def memorias() -> str:
    linhas, _ = _executar("SELECT id, texto FROM memorias WHERE ativo = 1 ORDER BY id DESC LIMIT 100")
    return "\n".join(f"{i}. {t}" for i, t in reversed(linhas))


def esquecer(numero: int) -> str:
    _, n = _executar("UPDATE memorias SET ativo = 0 WHERE id = ? AND ativo = 1", numero)
    return "Esquecido." if n else "Não achei essa memória."


# Lembretes e rotinas -------------------------------------------------------

def criar_lembrete(quando: str, texto: str) -> str:
    _checar("lembrete", texto)
    try:
        momento = datetime.strptime(quando.strip().replace("T", " ")[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return "Horário inválido: use AAAA-MM-DD HH:MM."
    if momento <= datetime.now() - timedelta(minutes=1):
        return "Esse horário já passou. Confirme o dia e a hora com o usuário."
    _, n = _executar("INSERT INTO lembretes (quando, texto) VALUES (?, ?)",
                     momento.isoformat(timespec="minutes"), texto.strip()[:300])
    return f"Lembrete {n} marcado para {momento:%d/%m às %H:%M}."


def criar_rotina(dias: list[int], hora: str, pedido: str) -> str:
    _checar("rotina", pedido)
    validos = sorted({d for d in dias if 0 <= d <= 6})
    try:
        hora = datetime.strptime(hora.strip(), "%H:%M").strftime("%H:%M")
    except ValueError:
        return "Hora inválida: use HH:MM."
    if not validos:
        return "Faltou o dia da semana."
    # Se o horário de hoje já passou, começa na próxima vez (não dispara na hora da criação)
    hoje = datetime.now()
    ultima = hoje.date().isoformat() if hora <= hoje.strftime("%H:%M") else ""
    _, n = _executar("INSERT INTO rotinas (dias, hora, pedido, ultima) VALUES (?, ?, ?, ?)",
                     ",".join(map(str, validos)), hora, pedido.strip()[:300], ultima)
    return f"Rotina {n} criada: {_nomes(validos)} às {hora}."


def _nomes(dias: list[int]) -> str:
    return "todo dia" if len(dias) == 7 else ", ".join(DIAS[d] for d in dias)


def agendados() -> str:
    lem, _ = _executar("SELECT id, quando, texto FROM lembretes WHERE ativo = 1 ORDER BY quando")
    rot, _ = _executar("SELECT id, dias, hora, pedido FROM rotinas WHERE ativo = 1 ORDER BY hora")
    linhas = [f"Lembrete {i}: {datetime.fromisoformat(q):%d/%m %H:%M} - {t}" for i, q, t in lem]
    linhas += [f"Rotina {i}: {_nomes([int(x) for x in d.split(',')])} às {h} - {p}" for i, d, h, p in rot]
    return "\n".join(linhas) or "Nenhum lembrete ou rotina."


def cancelar(tipo: str, numero: int) -> str:
    tabela = "rotinas" if tipo == "rotina" else "lembretes"
    _, n = _executar(f"UPDATE {tabela} SET ativo = 0 WHERE id = ? AND ativo = 1", numero)
    return "Cancelado." if n else f"Não achei esse {tipo}."


def vencidos(agora: datetime | None = None) -> list[tuple[str, str]]:
    """O que precisa disparar agora: [("aviso", frase) ou ("rotina", pedido)]. Marca como feito."""
    agora = agora or datetime.now()
    saida: list[tuple[str, str]] = []
    lem, _ = _executar("SELECT id, quando, texto FROM lembretes WHERE ativo = 1 AND quando <= ?",
                       agora.isoformat(timespec="minutes"))
    for numero, quando, texto in lem:
        _executar("UPDATE lembretes SET ativo = 0 WHERE id = ?", numero)
        atrasado = agora - datetime.fromisoformat(quando) > timedelta(minutes=5)
        extra = f" (era para {datetime.fromisoformat(quando):%d/%m às %H:%M})" if atrasado else ""
        saida.append(("aviso", f"lembrete: {texto}{extra}"))
    rot, _ = _executar("SELECT id, dias, hora, pedido, ultima FROM rotinas WHERE ativo = 1")
    hoje = agora.date().isoformat()
    for numero, dias, hora, pedido, ultima in rot:
        momento = datetime.fromisoformat(f"{hoje}T{hora}")
        if (str(agora.weekday()) in dias.split(",") and ultima != hoje
                and momento <= agora <= momento + ATRASO_ROTINA):
            _executar("UPDATE rotinas SET ultima = ? WHERE id = ?", hoje, numero)
            saida.append(("rotina", pedido))
    return saida


def iniciar_relogio(avisar: Callable[[str, str], None]) -> None:
    """Thread que confere lembretes e rotinas a cada 20 s."""
    def rodar() -> None:
        while True:
            try:
                for evento, texto in vencidos():
                    avisar(evento, texto)
            except Exception as erro:  # o relógio nunca para
                print(f"[agenda] {type(erro).__name__}: {erro}")
            time.sleep(20)

    threading.Thread(target=rodar, daemon=True).start()
