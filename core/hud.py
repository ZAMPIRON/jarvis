"""HUD em tela cheia (Fase 6): junta os dados e serve a página para o navegador do notebook.

- Só escuta em 127.0.0.1 (o próprio notebook) e confere o cabeçalho Host: nada sai pela rede.
- Uma thread atualiza os dados em ritmos diferentes, sem gastar o Claude Pro:
  máquinas a cada 5 s, Spotify, tarefas e uso do Claude a cada 15 s, agenda e e-mails a cada 5 min,
  prazos do Ajudante a cada 10 min, clima a cada 15 min.
- O jarvis.py avisa o estado do orbe (aguardando, ouvindo, pensando, falando) e a conversa.
- A página (hud/index.html + hud/hud.js) só usa textContent: assunto de e-mail nunca vira código.
"""
import json
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import psutil

import config

PASTA_PAGINA = config.RAIZ / "hud"
ARQUIVOS = {"/": ("index.html", "text/html; charset=utf-8"),
            "/hud.js": ("hud.js", "text/javascript; charset=utf-8")}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'")

_trava = threading.Lock()
_estado: dict = {"orbe": "aguardando", "voce": "", "jarvis": ""}
_navegador: subprocess.Popen | None = None
_pausado = threading.Event()   # modo noite: sem tela e sem coleta
_tela = {"url": "", "abrir": False}


# Recados do jarvis.py ------------------------------------------------------

def orbe(estado: str) -> None:
    with _trava:
        _estado["orbe"] = estado


def pergunta(texto: str) -> None:
    with _trava:
        _estado["voce"], _estado["jarvis"] = texto, ""


def resposta(trecho: str) -> None:
    with _trava:
        _estado["jarvis"] = f"{_estado['jarvis']} {trecho}".strip()[-600:]


def _guardar(**dados) -> None:
    with _trava:
        _estado.update(dados)


# Coleta dos dados ----------------------------------------------------------

def _clima() -> None:
    from ferramentas import CODIGOS_CLIMA
    r = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=10, params={
        "latitude": config.LATITUDE, "longitude": config.LONGITUDE,
        "current": "temperature_2m,relative_humidity_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "America/Sao_Paulo", "forecast_days": 1}).json()
    agora, dia = r["current"], r["daily"]
    _guardar(clima={"temp": round(agora["temperature_2m"]), "codigo": agora["weather_code"],
                    "texto": CODIGOS_CLIMA.get(agora["weather_code"], "tempo indefinido").capitalize(),
                    "umidade": agora["relative_humidity_2m"], "min": round(dia["temperature_2m_min"][0]),
                    "max": round(dia["temperature_2m_max"][0]),
                    "chuva": dia["precipitation_probability_max"][0]})


def _google() -> None:
    import google_conta
    try:
        total, lista = google_conta.emails_para_hud()
        _guardar(agenda=google_conta.eventos_hoje(), emails={"total": total, "lista": lista[:3]},
                 google_erro="")
    except google_conta.SemConexao as erro:
        _guardar(agenda=None, emails=None, google_erro=str(erro))
    _guardar(google_dias=google_conta.dias_para_renovar())


def _maquinas() -> None:
    bateria = psutil.sensors_battery()
    notebook = {"cpu": round(psutil.cpu_percent(interval=None)), "memoria": round(psutil.virtual_memory().percent),
                "disco": round(psutil.disk_usage("C:\\").percent)}
    if bateria:
        notebook.update(bateria=round(bateria.percent), carregando=bool(bateria.power_plugged))
    import agua
    _guardar(agua={"hoje": agua.copos_hoje(), "meta": agua.meta()})
    import pc
    status = pc.dados("/status")
    _guardar(notebook=notebook, pc=status if status and "cpu" in status else None,
             pc_online=status is not None)


def _spotify_e_tarefas() -> None:
    import musica
    import pc
    tarefas = pc.dados("/tarefas")
    _guardar(musica=musica.tocando_para_hud(), tarefas=(tarefas or {}).get("lista"))


def _uso_claude() -> None:
    import uso_ia
    _guardar(uso=uso_ia.resumo())


def _prazos() -> None:
    import ajudante
    try:
        _guardar(prazos=ajudante.para_hud())
    except ajudante.SemAjudante as erro:
        _guardar(prazos={"lista": None, "atrasados": 0, "erro": str(erro)})


RITMOS = [(_maquinas, 5), (_spotify_e_tarefas, 15), (_uso_claude, 15), (_google, 300), (_prazos, 600),
          (_clima, 900)]


def _coletar_sempre() -> None:
    proxima = {f: 0.0 for f, _ in RITMOS}
    while True:
        if _pausado.is_set():
            time.sleep(1)
            continue
        agora = time.monotonic()
        for funcao, intervalo in RITMOS:
            if agora >= proxima[funcao]:
                proxima[funcao] = agora + intervalo
                try:
                    funcao()
                except Exception as erro:  # um quadro com problema não derruba os outros
                    print(f"[hud] {funcao.__name__.strip('_')}: {type(erro).__name__}")
        time.sleep(1)


# Servidor da página --------------------------------------------------------

class _Pagina(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        hosts = {f"127.0.0.1:{config.PORTA_HUD}", f"localhost:{config.PORTA_HUD}"}
        if self.headers.get("Host") not in hosts:  # contra sites tentando ler o HUD
            return self._enviar(403, b"", "text/plain")
        if self.path == "/estado":
            with _trava:
                corpo = json.dumps(_estado, ensure_ascii=False).encode("utf-8")
            return self._enviar(200, corpo, "application/json; charset=utf-8")
        if self.path in ARQUIVOS:
            nome, tipo = ARQUIVOS[self.path]
            return self._enviar(200, (PASTA_PAGINA / nome).read_bytes(), tipo)
        self._enviar(404, b"", "text/plain")

    def _enviar(self, codigo: int, corpo: bytes, tipo: str) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args) -> None:
        pass


def dormir() -> None:
    """Modo noite: fecha a tela cheia e para de coletar (quase nada de CPU)."""
    _pausado.set()
    fechar()


def acordar() -> None:
    _pausado.clear()
    if _tela["abrir"] and not (_navegador and _navegador.poll() is None):
        abrir_navegador(_tela["url"])


def iniciar(abrir_tela: bool, dormindo: bool = False) -> None:
    """Sobe a coleta e o servidor; com abrir_tela, abre o navegador em tela cheia (de manhã, se dormindo)."""
    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", config.PORTA_HUD), _Pagina)
    except OSError as erro:
        print(f"[hud] não consegui abrir a porta {config.PORTA_HUD}: {erro}")
        return
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    threading.Thread(target=_coletar_sempre, daemon=True).start()
    url = f"http://127.0.0.1:{config.PORTA_HUD}/"
    print(f"[hud] painel em {url}")
    _tela.update(url=url, abrir=abrir_tela)
    if dormindo:
        _pausado.set()
    elif abrir_tela:
        abrir_navegador(url)


def abrir_navegador(url: str) -> None:
    """Edge (ou Chrome) em modo quiosque, num perfil só do HUD. Alt+F4 fecha."""
    global _navegador
    candidatos = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        shutil.which("msedge") or "", shutil.which("chrome") or "",
    ]
    exe = next((c for c in candidatos if c and Path(c).exists()), None)
    if not exe:
        print(f"[hud] não achei o Edge nem o Chrome. Abra {url} no navegador e aperte F11.")
        return
    perfil = config.RAIZ / ".hud_perfil"
    _navegador = subprocess.Popen([exe, f"--user-data-dir={perfil}", "--kiosk", url,
                                   "--edge-kiosk-type=fullscreen", "--no-first-run",
                                   "--disable-features=Translate", "--overscroll-history-navigation=0"])


def fechar() -> None:
    if _navegador and _navegador.poll() is None:
        _navegador.terminate()
