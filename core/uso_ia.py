"""Gasto de tokens do Claude pelo Jarvis e o limite do Pro (informado pelo próprio Claude a cada resposta).

- Tokens: o ResultMessage do Agent SDK traz o "usage" de cada pedido. Entrada = tudo o que o Claude leu
  (texto novo + contexto guardado em cache); saída = o que ele escreveu. Só conta o uso do Jarvis.
- Limite: o RateLimitEvent traz a porcentagem usada das janelas de 5 horas e de 7 dias da conta. Esse
  limite é da conta inteira (Jarvis + claude.ai + Claude Code), e só se atualiza quando o Jarvis usa o Claude.
- Sem dólar: ele usa o plano, não paga por token.
"""
from datetime import datetime, timedelta

import config
import memoria

JANELAS = {"five_hour": "5 horas", "seven_day": "7 dias"}


def registrar(usage: dict | None, origem: str) -> None:
    if not usage:
        return
    try:
        lida = int(usage.get("cache_read_input_tokens") or 0)
        criada = int(usage.get("cache_creation_input_tokens") or 0)
        memoria._executar(
            "INSERT INTO uso_ia (quando, ia, origem, entrada, cache_lida, cache_criada, saida) "
            "VALUES (?, 'claude', ?, ?, ?, ?, ?)", datetime.now().isoformat(timespec="seconds"), origem,
            int(usage.get("input_tokens") or 0), lida, criada, int(usage.get("output_tokens") or 0))
    except Exception as erro:  # contar nunca pode atrapalhar a conversa
        print(f"[uso] {type(erro).__name__}: {erro}")


def registrar_limite(info) -> None:
    """info = RateLimitInfo do Agent SDK."""
    try:
        bruto = getattr(info, "raw", None) or {}
        janelas = dict(bruto.get("unifiedWindows") or {})
        if not janelas and info.utilization is not None:
            janelas = {info.rate_limit_type: {"utilization": info.utilization, "resetsAt": info.resets_at}}
        agora = datetime.now().isoformat(timespec="seconds")
        for tipo, j in janelas.items():
            if tipo in JANELAS and j.get("utilization") is not None:
                memoria._executar("INSERT OR REPLACE INTO limite_ia (tipo, utilizacao, reseta, quando) "
                                  "VALUES (?, ?, ?, ?)", tipo, float(j["utilization"]),
                                  int(j.get("resetsAt") or 0), agora)
    except Exception as erro:
        print(f"[uso] limite: {type(erro).__name__}: {erro}")


def _somar(desde: datetime) -> dict:
    linhas, _ = memoria._executar(
        "SELECT COUNT(*), COALESCE(SUM(entrada + cache_lida + cache_criada), 0), COALESCE(SUM(saida), 0) "
        "FROM uso_ia WHERE ia = 'claude' AND quando >= ?", desde.isoformat(timespec="seconds"))
    pedidos, entrada, saida = linhas[0]
    return {"pedidos": pedidos, "entrada": entrada, "saida": saida}


def limites(agora: datetime | None = None) -> list[dict]:
    """Só o que o Claude informou; janela que já renovou não mostra porcentagem velha."""
    agora = agora or datetime.now()
    linhas, _ = memoria._executar("SELECT tipo, utilizacao, reseta, quando FROM limite_ia")
    saida = []
    for tipo, uso, reseta, quando in sorted(linhas, key=lambda x: list(JANELAS).index(x[0])):
        renova = datetime.fromtimestamp(reseta) if reseta else None
        if renova and renova <= agora:
            continue
        pct = round(uso * 100)
        saida.append({"janela": JANELAS[tipo], "pct": pct, "alerta": pct >= config.LIMITE_ALERTA,
                      "renova": renova.strftime("%d/%m %H:%M") if renova else "",
                      "lido": quando[11:16]})
    return saida


def resumo(agora: datetime | None = None) -> dict:
    agora = agora or datetime.now()
    hoje = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    return {"claude": {"hoje": _somar(hoje), "semana": _somar(hoje - timedelta(days=hoje.weekday())),
                       "mes": _somar(hoje.replace(day=1))},
            "limites": limites(agora)}


def _n(numero: int) -> str:
    return f"{numero:,}".replace(",", ".")


def _pedidos(n: int) -> str:
    return f"{n} pedido" if n == 1 else f"{n} pedidos"


def texto_falado() -> str:
    r = resumo()
    h, s = r["claude"]["hoje"], r["claude"]["semana"]
    partes = [f"Hoje o Claude respondeu {_pedidos(h['pedidos'])} do Jarvis, com {_n(h['entrada'])} tokens de "
              f"entrada e {_n(h['saida'])} de saída; na semana, {_pedidos(s['pedidos'])}."]
    if r["limites"]:
        partes.append("Do limite do Pro: " + " e ".join(
            f"{l['pct']}% na janela de {l['janela']}" for l in r["limites"]) + ".")
    else:
        partes.append("O limite do Pro ainda não foi informado desde a última renovação.")
    return " ".join(partes)
