"""Ações locais no Windows: apps, sistema, sites e arquivos. Cada função devolve uma frase curta.

Usado no notebook (pelo Jarvis) e no PC (pelo agente_pc, que importa este mesmo arquivo).

Bloqueios fixos (nível 3): WhatsApp, bancos, gerenciadores de senha, terminais e ferramentas de
disco; arquivos fora da pasta do usuário, AppData, pastas ocultas e segredos do Jarvis; apagar de vez.
"""
import ctypes
import difflib
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
from pathlib import Path

import psutil
from send2trash import send2trash

CASA = Path.home()
PASTA_JARVIS = Path(__file__).resolve().parent.parent
PASTAS_BUSCA = ["Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "OneDrive"]

APPS_BLOQUEADOS = re.compile(
    r"whatsapp|banco|itau|bradesco|santander|nubank|caixa|inter\b|c6|sicoob|sicredi|"
    r"senha|password|keepass|bitwarden|1password|lastpass|credencia|"
    r"powershell|prompt de comando|cmd|terminal|regedit|registro|diskpart|"
    r"gerenciamento (de )?(disco|computador)|formatar|restaurar|restauracao|recuperacao|redefinir")
PROCESSOS_PROTEGIDOS = {
    "explorer", "python", "pythonw", "svchost", "csrss", "winlogon", "dwm", "lsass", "services",
    "system", "smss", "wininit", "claude", "node", "tailscale", "tailscaled", "tailscale-ipn",
}
EXTENSOES_PROIBIDAS_ABRIR = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".scr",
                             ".com", ".reg", ".jse", ".wsf", ".hta", ".lnk", ".py"}
NOMES_SECRETOS = {".env", "credenciais_google.json", "token_google.json", "token_spotify.json"}
RAIZES_PROTEGIDAS = {CASA / p for p in PASTAS_BUSCA} | {CASA}


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in texto if not unicodedata.combining(c)).strip()


# Apps ----------------------------------------------------------------------

_apps_cache: dict[str, str] = {}


def _apps() -> dict[str, str]:
    """Nome do app -> AppID, pelo menu Iniciar (inclui apps da Microsoft Store)."""
    if not _apps_cache:
        cmd = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
               "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress")
        saida = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True,
                               timeout=30, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        for app in json.loads(saida.decode("utf-8")):
            if not APPS_BLOQUEADOS.search(normalizar(app["Name"])):
                _apps_cache[app["Name"]] = app["AppID"]
    return _apps_cache


def _achar_app(nome: str) -> tuple[str | None, str]:
    """Devolve (nome exato, "") ou (None, motivo)."""
    alvo = normalizar(nome)
    if APPS_BLOQUEADOS.search(alvo):
        return None, f"{nome} é bloqueado para o Jarvis."
    apps = _apps()
    por_norm = {normalizar(n): n for n in apps}
    if alvo in por_norm:
        return por_norm[alvo], ""
    contem = [n for k, n in por_norm.items() if alvo in k]
    if len(contem) == 1:
        return contem[0], ""
    if len(contem) > 1:
        return None, f"Achei vários: {', '.join(contem[:5])}. Qual deles?"
    parecido = difflib.get_close_matches(alvo, por_norm, n=1, cutoff=0.6)
    if parecido:
        return por_norm[parecido[0]], ""
    return None, f"Não achei o app {nome} instalado no notebook."


def abrir_app(nome: str) -> str:
    exato, motivo = _achar_app(nome)
    if not exato:
        return motivo
    subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{_apps()[exato]}"])
    return f"Abrindo {exato}."


def listar_apps() -> str:
    return "Apps que posso abrir no notebook: " + ", ".join(sorted(_apps()))


def _processos_do_app(nome: str) -> list[psutil.Process]:
    alvo = normalizar(nome).replace(" ", "")
    eu = os.getlogin().lower()
    achados = []
    for p in psutil.process_iter(["name", "username"]):
        exe = normalizar(Path(p.info["name"] or "").stem)
        dono = (p.info["username"] or "").lower()
        if exe in PROCESSOS_PROTEGIDOS or not dono.endswith("\\" + eu):
            continue  # só processos do próprio usuário, nunca do sistema
        if alvo and (alvo in exe or exe in alvo) and len(exe) >= 3:
            achados.append(p)
    return achados


def fechar_app(nome: str) -> str:
    if APPS_BLOQUEADOS.search(normalizar(nome)):
        return f"{nome} é bloqueado para o Jarvis."
    procs = _processos_do_app(nome)
    if not procs:
        return f"{nome} não está aberto, ou não posso fechá-lo."
    nomes = {p.info["name"] for p in procs}
    for exe in nomes:  # sem /F: o app pode pedir para salvar antes de fechar
        subprocess.run(["taskkill", "/IM", exe], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    return f"Pedi para fechar {nome}. Se tiver algo sem salvar, ele vai perguntar na tela."


# Sistema -------------------------------------------------------------------

_TECLA_VOL_MUDO, _TECLA_VOL_MENOS, _TECLA_VOL_MAIS = 0xAD, 0xAE, 0xAF


def _tecla(codigo: int, vezes: int = 1) -> None:
    for _ in range(vezes):
        ctypes.windll.user32.keybd_event(codigo, 0, 0, 0)
        ctypes.windll.user32.keybd_event(codigo, 0, 2, 0)
        time.sleep(0.01)


def volume(acao: str, nivel: int | None = None) -> str:
    """acao: definir (nivel 0-100), aumentar, diminuir, mudo. Cada tecla muda 2%."""
    if acao == "definir" and nivel is not None:
        nivel = max(0, min(100, nivel))
        _tecla(_TECLA_VOL_MENOS, 50)
        _tecla(_TECLA_VOL_MAIS, round(nivel / 2))
        return f"Volume em {nivel} por cento."
    if acao == "aumentar":
        _tecla(_TECLA_VOL_MAIS, 5)
        return "Aumentei o volume."
    if acao == "diminuir":
        _tecla(_TECLA_VOL_MENOS, 5)
        return "Diminuí o volume."
    if acao == "mudo":
        _tecla(_TECLA_VOL_MUDO)
        return "Liguei ou desliguei o mudo."
    return "Não entendi o que fazer com o volume."


def bloquear_tela() -> str:
    ctypes.windll.user32.LockWorkStation()
    return "Tela bloqueada."


def desligar(reiniciar: bool = False) -> str:
    modo, verbo = ("/r", "Reiniciando") if reiniciar else ("/s", "Desligando")
    subprocess.run(["shutdown", modo, "/t", "60", "/c", f"Jarvis: {verbo.lower()} em 1 minuto."],
                   creationflags=subprocess.CREATE_NO_WINDOW)
    return f"{verbo} o notebook em um minuto. Para desistir, diga: cancela o desligamento."


def cancelar_desligamento() -> str:
    r = subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return "Desligamento cancelado." if r.returncode == 0 else "Não havia desligamento agendado."


# Arquivos ------------------------------------------------------------------

def _seguro(caminho: str | Path) -> Path:
    """Garante que o caminho está na pasta do usuário e fora de áreas proibidas."""
    p = Path(os.path.expandvars(str(caminho))).expanduser()
    if not p.is_absolute():
        p = CASA / p
    p = p.resolve()
    try:
        partes = p.relative_to(CASA).parts
    except ValueError:
        raise PermissionError("só posso mexer em arquivos da sua pasta de usuário") from None
    if partes and partes[0].lower() == "appdata":
        raise PermissionError("a pasta AppData é protegida")
    if any(parte.startswith(".") for parte in partes):
        raise PermissionError("pastas e arquivos ocultos são protegidos")
    if p.name.lower() in NOMES_SECRETOS:
        raise PermissionError("esse arquivo guarda segredos do Jarvis")
    if p == PASTA_JARVIS or PASTA_JARVIS in p.parents:
        raise PermissionError("essa é a pasta do próprio Jarvis")
    return p


def buscar_arquivos(nome: str, maximo: int = 15) -> str:
    palavras = normalizar(nome).split()
    achados, limite = [], time.monotonic() + 6
    for pasta in PASTAS_BUSCA:
        raiz = CASA / pasta
        if not raiz.exists():
            continue
        for atual, dirs, arquivos in os.walk(raiz):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in {"node_modules", ".venv"}]
            for item in dirs + arquivos:
                if all(w in normalizar(item) for w in palavras):
                    achados.append(str(Path(atual) / item))
            if len(achados) >= maximo or time.monotonic() > limite:
                break
        if len(achados) >= maximo or time.monotonic() > limite:
            break
    if not achados:
        return f"Não achei nada com '{nome}' nas suas pastas."
    return "Encontrei:\n" + "\n".join(achados[:maximo])


def abrir_site(url: str) -> str:
    url = url.strip()
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    if APPS_BLOQUEADOS.search(normalizar(url)) or "web.whatsapp" in url.lower():
        return "Esse site é bloqueado para o Jarvis."
    os.startfile(url)
    return f"Abrindo {url.split('//', 1)[1].split('/', 1)[0]}."


def abrir_arquivo(caminho: str) -> str:
    p = _seguro(caminho)
    if not p.exists():
        return f"Não achei {p.name}."
    if p.is_file() and p.suffix.lower() in EXTENSOES_PROIBIDAS_ABRIR:
        return f"Não abro programas ou scripts ({p.suffix}) por segurança."
    os.startfile(p)
    return f"Abrindo {p.name}."


def mover_arquivo(origem: str, destino: str) -> str:
    o = _seguro(origem)
    if not o.exists():
        return f"Não achei {o.name}."
    if o in RAIZES_PROTEGIDAS:
        return "Essa é uma pasta principal do sistema, não vou mexer nela."
    d = _seguro(destino)
    if d.is_dir():
        d = _seguro(d / o.name)
    if d.exists():
        return f"Já existe {d.name} no destino. Não vou sobrescrever."
    if not d.parent.exists():
        return f"A pasta de destino {d.parent.name} não existe."
    shutil.move(str(o), str(d))
    return f"Pronto: {o.name} agora está em {d}."


def mandar_para_lixeira(caminho: str) -> str:
    p = _seguro(caminho)
    if not p.exists():
        return f"Não achei {p.name}."
    if p in RAIZES_PROTEGIDAS:
        return "Essa é uma pasta principal do sistema, não vou apagar."
    send2trash(str(p))
    return f"Mandei {p.name} para a lixeira. Dá para recuperar de lá."
