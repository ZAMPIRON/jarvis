"""Conversa com o agente do PC principal (gu) pela rede Tailscale."""
import httpx

import config


def _pedir(metodo: str, caminho: str, dados: dict | None = None, tempo: float = 15) -> str:
    try:
        r = httpx.request(metodo, f"{config.AGENTE_PC_URL}{caminho}", json=dados, timeout=tempo,
                          headers={"Authorization": f"Bearer {config.AGENTE_PC_TOKEN}"})
        if r.status_code == 404:
            return "O agente do PC está desatualizado: rode atualizar_pc.bat no PC."
        r.raise_for_status()
        return r.json().get("resumo", r.text)
    except httpx.HTTPError as erro:
        return f"O agente do PC não respondeu ({type(erro).__name__}). O PC pode estar desligado."


def acao(nome: str, *args) -> str:
    """Mesmas ações do notebook (abrir_app, volume, mover_arquivo...), feitas no PC."""
    return _pedir("POST", "/acao", {"nome": nome, "args": list(args)}, tempo=40)


def aviso(texto: str) -> str:
    return _pedir("POST", "/aviso", {"texto": texto})


def nova_tarefa(tipo: str, url: str = "", caminho: str = "", destino: str = "") -> str:
    return _pedir("POST", "/tarefas", {"tipo": tipo, "url": url, "caminho": caminho, "destino": destino})


def tarefas() -> str:
    return _pedir("GET", "/tarefas")


def estimar_limpeza() -> str:
    return _pedir("GET", "/limpeza/estimativa", tempo=60)
