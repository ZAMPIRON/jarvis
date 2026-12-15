"""Agente Jarvis do PC principal (Fase 5).

Só aceita pedidos vindos da rede Tailscale (ou do próprio PC) com o token secreto.
- Ações no PC: as mesmas do notebook (core/notebook.py), com os mesmos bloqueios.
- Avisos na tela do PC (notificações do Windows).
- Fila de tarefas demoradas em segundo plano (tarefas.py); ao terminar, avisa aqui e no notebook.
- Atalho Ctrl+Alt+J: acorda o Jarvis no notebook (como dizer "Jarvis").
"""
from pathlib import Path
import ctypes
import ctypes.wintypes
import ipaddress
import json
import os
import secrets
import sys
import threading

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA.parent / "core"))  # para usar core/notebook.py

import httpx
import psutil
import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

import avisos
import notebook
import tarefas

load_dotenv(PASTA.parent / ".env")
TOKEN = os.getenv("AGENTE_PC_TOKEN", "")
PORTA = int(os.getenv("AGENTE_PC_PORTA", "8765"))
NOTEBOOK_URL = os.getenv("JARVIS_NOTEBOOK_URL", "http://lenovo-paula:8766").rstrip("/")
REDE_TAILSCALE = ipaddress.ip_network("100.64.0.0/10")

app = FastAPI(title="Agente Jarvis")

# Ações que o notebook pode pedir (nome -> função de core/notebook.py). Nada fora desta lista roda.
ACOES = {
    "listar_apps": notebook.listar_apps, "abrir_app": notebook.abrir_app,
    "fechar_app": notebook.fechar_app, "volume": notebook.volume,
    "bloquear_tela": notebook.bloquear_tela, "desligar": notebook.desligar,
    "cancelar_desligamento": notebook.cancelar_desligamento, "buscar_arquivos": notebook.buscar_arquivos,
    "abrir_arquivo": notebook.abrir_arquivo, "abrir_site": notebook.abrir_site,
    "mover_arquivo": notebook.mover_arquivo, "mandar_para_lixeira": notebook.mandar_para_lixeira,
}
TAREFAS = {
    "baixar": (tarefas.baixar, "baixar {url}"),
    "organizar_downloads": (tarefas.organizar_downloads, "organizar a pasta Downloads"),
    "compactar": (tarefas.compactar, "compactar {caminho}"),
    "copiar": (tarefas.copiar, "copiar {caminho} para {destino}"),
    "limpeza": (tarefas.limpeza, "limpar arquivos temporários"),
}


def avisar_notebook(texto: str, caminho: str = "/aviso") -> bool:
    try:
        r = httpx.post(f"{NOTEBOOK_URL}{caminho}", json={"texto": texto},
                       headers={"Authorization": f"Bearer {TOKEN}"}, timeout=5)
        return r.status_code == 200
    except httpx.HTTPError:
        return False


def tarefa_terminou(t: tarefas.Tarefa) -> None:
    ok = t.estado == "pronta"
    avisos.avisar(t.resultado, "Jarvis: tarefa pronta" if ok else "Jarvis: tarefa falhou")
    avisar_notebook(f"Tarefa do PC {'terminada' if ok else 'falhou'}: {t.resultado}")


FILA = tarefas.Fila(ao_terminar=tarefa_terminou)


def autorizar(request: Request, authorization: str = Header(default="")) -> None:
    origem = ipaddress.ip_address(request.client.host)
    if not (origem.is_loopback or origem in REDE_TAILSCALE):
        raise HTTPException(403, "Origem fora da rede Tailscale")
    if not TOKEN or not secrets.compare_digest(authorization, f"Bearer {TOKEN}"):
        raise HTTPException(401, "Token inválido")


def carregar_apps() -> dict[str, str]:
    return json.loads((PASTA / "apps.json").read_text(encoding="utf-8"))


@app.get("/ping", dependencies=[Depends(autorizar)])
def ping() -> dict:
    return {"ok": True}


def segundos_ocioso() -> float:
    """Há quanto tempo ninguém mexe no mouse ou teclado (só o tempo, nada do que foi digitado)."""
    class Ultima(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    u = Ultima(ctypes.sizeof(Ultima), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(u))
    return ((ctypes.windll.kernel32.GetTickCount() - u.dwTime) & 0xFFFFFFFF) / 1000


@app.get("/status", dependencies=[Depends(autorizar)])
def status() -> dict:
    disco = psutil.disk_usage("C:\\" if sys.platform == "win32" else "/")
    cpu, mem = psutil.cpu_percent(interval=0.5), psutil.virtual_memory().percent
    resumo = (f"PC principal: CPU {cpu}%, memória {mem}%, "
              f"disco C: {disco.percent}% usado ({disco.free // 2**30} GB livres).")
    return {"resumo": resumo, "cpu": round(cpu), "memoria": round(mem), "disco": round(disco.percent),
            "livre_gb": disco.free // 2**30, "ocioso_s": round(segundos_ocioso())}


class PedidoAbrir(BaseModel):
    app: str


@app.post("/abrir", dependencies=[Depends(autorizar)])
def abrir(pedido: PedidoAbrir) -> dict:
    """Atalhos de apps.json (ex.: spotify) e, se não houver, qualquer app do menu Iniciar."""
    lista = carregar_apps()
    nome = pedido.app.strip().lower()
    if nome in lista:
        os.startfile(lista[nome])
        return {"resumo": f"Abri o {nome} no PC."}
    return {"resumo": notebook.abrir_app(pedido.app)}


class PedidoAcao(BaseModel):
    nome: str
    args: list = []


@app.post("/acao", dependencies=[Depends(autorizar)])
def acao(pedido: PedidoAcao) -> dict:
    funcao = ACOES.get(pedido.nome)
    if not funcao:
        return {"resumo": f"Ação desconhecida: {pedido.nome}."}
    try:
        resumo = funcao(*pedido.args)
    except PermissionError as erro:
        resumo = f"Bloqueado: {erro}."
    except Exception as erro:
        resumo = f"Não consegui: {erro}"
    print(f"[agente] {pedido.nome}: {resumo}")
    return {"resumo": resumo}


class PedidoAviso(BaseModel):
    texto: str
    titulo: str = "Jarvis"


@app.post("/aviso", dependencies=[Depends(autorizar)])
def aviso(pedido: PedidoAviso) -> dict:
    avisos.avisar(pedido.texto, pedido.titulo)
    return {"resumo": "Aviso mostrado na tela do PC."}


class PedidoTarefa(BaseModel):
    tipo: str
    url: str = ""
    caminho: str = ""
    destino: str = ""


@app.post("/tarefas", dependencies=[Depends(autorizar)])
def nova_tarefa(pedido: PedidoTarefa) -> dict:
    if pedido.tipo not in TAREFAS:
        return {"resumo": f"Tipo de tarefa desconhecido: {pedido.tipo}."}
    funcao, modelo = TAREFAS[pedido.tipo]
    args = {"baixar": [pedido.url], "compactar": [pedido.caminho],
            "copiar": [pedido.caminho, pedido.destino]}.get(pedido.tipo, [])
    t = FILA.adicionar(modelo.format(**pedido.model_dump()), lambda: funcao(*args))
    return {"resumo": f"Tarefa #{t.id} na fila do PC: {t.descricao}. Aviso quando terminar."}


@app.get("/tarefas", dependencies=[Depends(autorizar)])
def listar_tarefas() -> dict:
    return {"resumo": FILA.resumo(), "lista": FILA.lista()}


@app.get("/limpeza/estimativa", dependencies=[Depends(autorizar)])
def estimativa_limpeza() -> dict:
    return {"resumo": tarefas.estimar_limpeza()}


# Atalho Ctrl+Alt+J ---------------------------------------------------------

def escutar_atalho() -> None:
    """Registra Ctrl+Alt+J no Windows; ao apertar, acorda o Jarvis no notebook."""
    MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, WM_HOTKEY = 0x1, 0x2, 0x4000, 0x0312
    user32 = ctypes.windll.user32
    if not user32.RegisterHotKey(None, 1, MOD_ALT | MOD_CONTROL | MOD_NOREPEAT, ord("J")):
        print("[atalho] Ctrl+Alt+J já está em uso por outro programa; atalho desligado.")
        return
    print("[atalho] Ctrl+Alt+J ativo: acorda o Jarvis no notebook.")
    msg = ctypes.wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == WM_HOTKEY:
            def acordar() -> None:
                if not avisar_notebook("", "/acordar"):
                    avisos.avisar("O notebook não respondeu. O Jarvis está ligado lá?", "Jarvis")
            threading.Thread(target=acordar, daemon=True).start()


if __name__ == "__main__":
    if not TOKEN:
        sys.exit("Falta AGENTE_PC_TOKEN no arquivo .env")
    threading.Thread(target=escutar_atalho, daemon=True).start()
    print(f"Agente Jarvis ouvindo na porta {PORTA}. Ctrl+C para parar.")
    uvicorn.run(app, host="0.0.0.0", port=PORTA, log_level="warning")
