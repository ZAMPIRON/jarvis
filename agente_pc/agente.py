"""Agente Jarvis do PC principal, Fase 1.

Só aceita pedidos vindos da rede Tailscale (ou do próprio PC) com o token secreto,
e só abre aplicativos que estão em apps.json.
"""
from pathlib import Path
import ipaddress
import json
import os
import secrets
import subprocess
import sys

import psutil
import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

PASTA = Path(__file__).resolve().parent
load_dotenv(PASTA.parent / ".env")
TOKEN = os.getenv("AGENTE_PC_TOKEN", "")
PORTA = int(os.getenv("AGENTE_PC_PORTA", "8765"))
REDE_TAILSCALE = ipaddress.ip_network("100.64.0.0/10")

app = FastAPI(title="Agente Jarvis")


def carregar_apps() -> dict[str, str]:
    return json.loads((PASTA / "apps.json").read_text(encoding="utf-8"))


def autorizar(request: Request, authorization: str = Header(default="")) -> None:
    origem = ipaddress.ip_address(request.client.host)
    if not (origem.is_loopback or origem in REDE_TAILSCALE):
        raise HTTPException(403, "Origem fora da rede Tailscale")
    if not TOKEN or not secrets.compare_digest(authorization, f"Bearer {TOKEN}"):
        raise HTTPException(401, "Token inválido")


@app.get("/ping", dependencies=[Depends(autorizar)])
def ping() -> dict:
    return {"ok": True}


@app.get("/status", dependencies=[Depends(autorizar)])
def status() -> dict:
    disco = psutil.disk_usage("C:\\" if sys.platform == "win32" else "/")
    resumo = (f"PC principal: CPU {psutil.cpu_percent(interval=0.5)}%, "
              f"memória {psutil.virtual_memory().percent}%, "
              f"disco C: {disco.percent}% usado ({disco.free // 2**30} GB livres).")
    return {"resumo": resumo}


@app.get("/apps", dependencies=[Depends(autorizar)])
def apps() -> dict:
    return {"apps": sorted(carregar_apps())}


class PedidoAbrir(BaseModel):
    app: str


@app.post("/abrir", dependencies=[Depends(autorizar)])
def abrir(pedido: PedidoAbrir) -> dict:
    lista = carregar_apps()
    nome = pedido.app.strip().lower()
    if nome not in lista:
        return {"resumo": f"'{pedido.app}' não está na lista de apps liberados: {', '.join(sorted(lista))}."}
    alvo = lista[nome]
    try:
        os.startfile(alvo)  # funciona com .exe registrados e links como spotify:
    except (OSError, AttributeError):
        subprocess.Popen(alvo, shell=True)
    print(f"[agente] abri {nome} -> {alvo}")
    return {"resumo": f"Abri o {nome} no PC."}


if __name__ == "__main__":
    if not TOKEN:
        sys.exit("Falta AGENTE_PC_TOKEN no arquivo .env")
    print(f"Agente Jarvis ouvindo na porta {PORTA}. Ctrl+C para parar.")
    uvicorn.run(app, host="0.0.0.0", port=PORTA, log_level="warning")
