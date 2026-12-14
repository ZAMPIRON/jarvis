"""As únicas ações no computador que uma habilidade criada por voz pode usar.

Os imports ficam dentro das funções de propósito: assim a habilidade não alcança outros módulos.
"""


def _teste() -> bool:
    from os import environ
    return environ.get("JARVIS_TESTE") == "1"


def abrir_site(url: str) -> str:
    """Abre um site no navegador do notebook."""
    if _teste():
        return f"[teste] abriria o site {url}"
    import notebook
    return notebook.abrir_site(str(url))


def abrir_app(nome: str) -> str:
    """Abre um app instalado no notebook."""
    if _teste():
        return f"[teste] abriria o app {nome}"
    import notebook
    return notebook.abrir_app(str(nome))


def avisar_pc(texto: str) -> str:
    """Mostra um aviso na tela do PC principal."""
    if _teste():
        return f"[teste] mostraria no PC: {texto}"
    import pc
    return pc.aviso(str(texto))
