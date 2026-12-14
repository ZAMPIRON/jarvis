"""Recebe recados do PC (Fase 5): atalho Ctrl+Alt+J (/acordar) e tarefa pronta (/aviso).

Só aceita a rede Tailscale (ou o próprio notebook) com o mesmo token do agente.
Leve de propósito (biblioteca padrão), porque o notebook tem só 2 núcleos.
"""
import ipaddress
import json
import secrets
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import config

REDE_TAILSCALE = ipaddress.ip_network("100.64.0.0/10")


def iniciar(ao_receber: Callable[[str, str], None]) -> None:
    """Sobe o servidor numa thread. ao_receber(evento, texto): evento é 'acordar' ou 'aviso'."""

    class Recados(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            origem = ipaddress.ip_address(self.client_address[0])
            if not (origem.is_loopback or origem in REDE_TAILSCALE):
                return self._responder(403)
            token = self.headers.get("Authorization", "")
            if not config.AGENTE_PC_TOKEN or not secrets.compare_digest(
                    token, f"Bearer {config.AGENTE_PC_TOKEN}"):
                return self._responder(401)
            evento = {"/acordar": "acordar", "/aviso": "aviso"}.get(self.path)
            if not evento:
                return self._responder(404)
            try:
                tamanho = min(int(self.headers.get("Content-Length", 0)), 10_000)
                texto = str(json.loads(self.rfile.read(tamanho) or b"{}").get("texto", ""))[:500]
            except (ValueError, AttributeError):
                return self._responder(400)
            ao_receber(evento, texto)
            self._responder(200)

        def _responder(self, codigo: int) -> None:
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok": true}' if codigo == 200 else b'{"ok": false}')

        def log_message(self, *args) -> None:  # sem poluir a tela do Jarvis
            pass

    try:
        servidor = ThreadingHTTPServer(("0.0.0.0", config.PORTA_NOTEBOOK), Recados)
    except OSError as erro:
        print(f"[recados] não consegui abrir a porta {config.PORTA_NOTEBOOK}: {erro}")
        return
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    print(f"[recados] ouvindo o PC na porta {config.PORTA_NOTEBOOK} (atalho Ctrl+Alt+J e avisos).")
