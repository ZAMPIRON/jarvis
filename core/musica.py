"""Spotify pela Web API (Fase 4, parte B). Precisa de Premium para controlar a reprodução.

Login uma vez com conectar_spotify.bat (PKCE: só o Client ID, sem segredo do app).
A permissão fica em token_spotify.json (segredo, no .gitignore).
"""
import time
from collections.abc import Callable

import httpx
import spotipy
from spotipy.cache_handler import CacheFileHandler
from spotipy.oauth2 import SpotifyPKCE

import config

ESCOPOS = ("user-read-playback-state user-modify-playback-state "
           "user-read-currently-playing playlist-read-private")
REDIRECT = "http://127.0.0.1:8888/callback"
ARQ_TOKEN = config.RAIZ / "token_spotify.json"
TIPOS = {"musica": "track", "artista": "artist", "album": "album", "playlist": "playlist"}


class SemConexao(Exception):
    pass


def _auth(abrir_navegador: bool = False) -> SpotifyPKCE:
    if not config.SPOTIFY_CLIENT_ID:
        raise SemConexao("Falta o SPOTIFY_CLIENT_ID no arquivo .env.")
    return SpotifyPKCE(client_id=config.SPOTIFY_CLIENT_ID, redirect_uri=REDIRECT, scope=ESCOPOS,
                       cache_handler=CacheFileHandler(cache_path=str(ARQ_TOKEN)),
                       open_browser=abrir_navegador)


def conectar() -> str:
    """Abre o navegador para o login (uma vez) e devolve o nome da conta."""
    auth = _auth(abrir_navegador=True)
    auth.get_access_token()
    return spotipy.Spotify(auth_manager=auth).current_user()["display_name"]


def _sp() -> spotipy.Spotify:
    auth = _auth()
    if not auth.cache_handler.get_cached_token():
        raise SemConexao("O Spotify ainda não foi conectado (rodar conectar_spotify.bat).")
    return spotipy.Spotify(auth_manager=auth, requests_timeout=10, retries=1)


# Dispositivos --------------------------------------------------------------

def _dispositivos(sp: spotipy.Spotify) -> list[dict]:
    return [d for d in sp.devices().get("devices", []) if not d.get("is_restricted")]


def _escolher_dispositivo(sp: spotipy.Spotify, nome: str = "") -> dict | None:
    disps = _dispositivos(sp)
    if nome:
        for d in disps:
            if nome.lower() in d["name"].lower():
                return d
    ativos = [d for d in disps if d["is_active"]]
    if ativos:
        return ativos[0]
    preferido = config.SPOTIFY_DISPOSITIVO.lower()
    for d in disps:
        if preferido and preferido in d["name"].lower():
            return d
    return disps[0] if disps else None


def _abrir_spotify_no_pc() -> bool:
    try:
        r = httpx.post(f"{config.AGENTE_PC_URL}/abrir", json={"app": "spotify"},
                       headers={"Authorization": f"Bearer {config.AGENTE_PC_TOKEN}"}, timeout=8)
        return r.status_code == 200
    except httpx.HTTPError:
        return False


def _garantir_dispositivo(sp: spotipy.Spotify, nome: str = "") -> dict | None:
    """Acha onde tocar. Se não houver nenhum Spotify aberto, abre o do PC e espera aparecer."""
    disp = _escolher_dispositivo(sp, nome)
    if disp or not _abrir_spotify_no_pc():
        return disp
    for _ in range(8):
        time.sleep(2)
        disp = _escolher_dispositivo(sp, nome)
        if disp:
            return disp
    return None


def _acordar(sp: spotipy.Spotify, disp: dict) -> None:
    """Aparelho aberto mas parado: passa a reprodução para ele antes de mandar tocar."""
    if not disp["is_active"]:
        sp.transfer_playback(disp["id"], force_play=False)
        time.sleep(1)


def _com_erros(funcao: Callable[[], str]) -> str:
    try:
        return funcao()
    except SemConexao as erro:
        return str(erro)
    except spotipy.SpotifyException as erro:
        motivo, texto = (erro.reason or "").upper(), (erro.msg or "").lower()
        if motivo == "PREMIUM_REQUIRED":
            return "O Spotify diz que essa conta não é Premium."
        if motivo == "NO_ACTIVE_DEVICE" or "no active device" in texto:
            return "Nenhum Spotify ativo. Abra o Spotify no PC ou no celular e peça de novo."
        if "scope" in texto:
            return "Falta uma permissão no login do Spotify: rodar conectar_spotify.bat de novo."
        if "not registered" in texto or "user may not be registered" in texto:
            return "Sua conta não está liberada no app do Spotify Developer (User Management)."
        if "restriction" in texto or erro.http_status == 403:
            return "O Spotify não deixou fazer isso agora (por exemplo, pausar algo que já está pausado)."
        return f"O Spotify deu erro {erro.http_status}: {motivo or texto[:80]}."
    except Exception as erro:
        return f"Não consegui falar com o Spotify ({type(erro).__name__})."


# Ações ---------------------------------------------------------------------

def tocar(busca: str, tipo: str = "musica", dispositivo: str = "") -> str:
    def rodar() -> str:
        sp = _sp()
        tipo_api = TIPOS.get(tipo, "track")
        uri, nome = None, ""
        if tipo_api == "playlist":  # primeiro as playlists dele
            for pl in sp.current_user_playlists(limit=50).get("items", []):
                if pl and busca.lower() in pl["name"].lower():
                    uri, nome = pl["uri"], pl["name"]
                    break
        if not uri:
            itens = sp.search(q=busca, type=tipo_api, limit=1, market="BR")
            itens = [i for i in itens[f"{tipo_api}s"]["items"] if i]
            if not itens:
                return f"Não achei {tipo} {busca} no Spotify."
            item = itens[0]
            uri = item["uri"]
            nome = item["name"] + (f", de {item['artists'][0]['name']}" if item.get("artists") else "")
        disp = _garantir_dispositivo(sp, dispositivo)
        if not disp:
            return "Não achei nenhum Spotify aberto, nem consegui abrir o do PC."
        _acordar(sp, disp)
        if tipo_api == "track":
            sp.start_playback(device_id=disp["id"], uris=[uri])
        else:
            sp.start_playback(device_id=disp["id"], context_uri=uri)
        return f"Tocando {nome} no {disp['name']}."
    return _com_erros(rodar)


def controlar(acao: str, nivel: int | None = None) -> str:
    """acao: pausar, continuar, proxima, anterior, volume (nivel 0-100), aleatorio_on, aleatorio_off."""
    def rodar() -> str:
        sp = _sp()
        if acao == "continuar":
            disp = _garantir_dispositivo(sp)
            if not disp:
                return "Não achei nenhum Spotify aberto."
            _acordar(sp, disp)
            sp.start_playback(device_id=disp["id"])
            return "Continuando a música."
        acoes = {
            "pausar": (sp.pause_playback, "Música pausada."),
            "proxima": (sp.next_track, "Próxima música."),
            "anterior": (sp.previous_track, "Voltando uma música."),
            "aleatorio_on": (lambda: sp.shuffle(True), "Modo aleatório ligado."),
            "aleatorio_off": (lambda: sp.shuffle(False), "Modo aleatório desligado."),
        }
        if acao == "volume" and nivel is not None:
            sp.volume(max(0, min(100, nivel)))
            return f"Volume do Spotify em {nivel} por cento."
        if acao not in acoes:
            return "Não entendi o que fazer com a música."
        funcao, frase = acoes[acao]
        funcao()
        return frase
    return _com_erros(rodar)


def tocando_agora() -> str:
    def rodar() -> str:
        atual = _sp().current_playback()
        if not atual or not atual.get("item"):
            return "Nada tocando no Spotify agora."
        item = atual["item"]
        estado = "tocando" if atual["is_playing"] else "pausado"
        artista = item["artists"][0]["name"] if item.get("artists") else ""
        return f"{estado.capitalize()}: {item['name']}, de {artista}, no {atual['device']['name']}."
    return _com_erros(rodar)


def tocando_para_hud() -> dict | None:
    """Para o HUD: música atual (ou None). Erros viram None: o HUD só esconde o quadro."""
    try:
        atual = _sp().current_playback()
    except Exception:
        return None
    if not atual or not atual.get("item"):
        return None
    item = atual["item"]
    duracao = item.get("duration_ms") or 1
    return {"musica": item["name"],
            "artista": ", ".join(a["name"] for a in item.get("artists", [])),
            "dispositivo": atual["device"]["name"], "tocando": atual["is_playing"],
            "progresso": round(100 * (atual.get("progress_ms") or 0) / duracao)}


def listar_dispositivos() -> str:
    def rodar() -> str:
        disps = _dispositivos(_sp())
        if not disps:
            return "Nenhum Spotify aberto agora (PC, celular ou notebook)."
        return "Spotify aberto em: " + ", ".join(
            d["name"] + (" (tocando)" if d["is_active"] else "") for d in disps)
    return _com_erros(rodar)


def transferir(dispositivo: str) -> str:
    def rodar() -> str:
        sp = _sp()
        disp = _escolher_dispositivo(sp, dispositivo)
        if not disp or dispositivo.lower() not in disp["name"].lower():
            return f"Não achei o Spotify aberto em {dispositivo}."
        sp.transfer_playback(disp["id"], force_play=True)
        return f"Passei a música para o {disp['name']}."
    return _com_erros(rodar)
