"""Prazos do "Ajudante do Gustavo" (https://zampiron.github.io/ajudante-do-gustavo/). SÓ LEITURA.

O Ajudante junta os prazos do mesmo jeito que js/dados.js (montarEventos) faz no site:
- prazos fixos nos arquivos do site: dados/curadoria.js e dados/adicionadas.js;
- o que ele muda pelo site fica no Firestore, coleção "dados" (um documento por grupo~chave, com
  "valor" em JSON): prazosFeitos, ajustesPrazo (data/texto/tipo/oculto), extras (prazos e faculdades
  novas) e tarefasPedidas (tarefas que a Ana Paula pede, com prazo).

Este módulo só faz GET nos arquivos e no Firestore (e o POST do login). Nunca grava nada no Ajudante.
A senha fica no .env (JARVIS_AJUDANTE_SENHA); a chave do Firebase é pública e vem do próprio site.
"""
import json
import re
import threading
import time
from datetime import date, timedelta

import httpx

import config

DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
TIPOS = {"aplicacao": "aplicação", "bolsa": "bolsa", "ingles": "inglês", "portfolio": "portfólio",
         "resultado": "resultado", "decisao": "decisão", "tarefa": "tarefa"}
VALIDADE_S = 600          # relê o Ajudante no máximo a cada 10 min
ATRASO_MAX_DIAS = 30      # atrasados mais velhos que isso já não aparecem

_trava = threading.Lock()
_cache: tuple[float, list[dict], str] | None = None   # (quando, prazos, erro da nuvem)
_login: tuple[float, str] | None = None               # (vence em, token)


class SemAjudante(Exception):
    pass


# Leitura dos arquivos .js do site ------------------------------------------

def _js_para_python(texto: str, nome: str):
    """Lê o objeto de "window.NOME = {...};" (JavaScript simples, sem funções) como dados Python."""
    inicio = texto.index("=", texto.index(f"window.{nome}")) + 1
    s, i, n, saida = texto, inicio, len(texto), []
    while i < n:
        c = s[i]
        if c in "\"'":
            j, partes = i + 1, []
            while s[j] != c:
                if s[j] == "\\":
                    partes.append(s[j:j + 2]); j += 2; continue
                partes.append('\\"' if s[j] == '"' else s[j]); j += 1
            conteudo = "".join(partes).replace("\\'", "'")  # \' não existe em JSON
            saida.append(f'"{conteudo}"'); i = j + 1
        elif s.startswith("//", i):
            fim = s.find("\n", i); i = n if fim < 0 else fim
        elif s.startswith("/*", i):
            i = s.index("*/", i) + 2
        elif c.isdigit():
            m = re.match(r"\d[\d.eE+-]*", s[i:]); saida.append(m.group()); i += len(m.group())
        elif c.isalpha() or c in "_$":
            palavra = re.match(r"[A-Za-z_$][\w$]*", s[i:]).group(); i += len(palavra)
            saida.append(palavra if palavra in ("true", "false", "null")
                         else "null" if palavra == "undefined" else json.dumps(palavra))
        elif c in "}]":
            while saida and saida[-1].isspace():
                saida.pop()
            if saida and saida[-1] == ",":  # vírgula sobrando antes de fechar
                saida.pop()
            saida.append(c); i += 1
        else:
            saida.append(c); i += 1
    return json.JSONDecoder().raw_decode("".join(saida).lstrip())[0]


def _baixar(caminho: str) -> str:
    r = httpx.get(config.AJUDANTE_URL + caminho, timeout=20)
    r.raise_for_status()
    return r.text


# Nuvem (Firestore), só leitura ---------------------------------------------

def _token(nuvem: dict, email: str) -> str:
    global _login
    if _login and time.time() < _login[0]:
        return _login[1]
    if not config.AJUDANTE_SENHA:
        raise SemAjudante("falta a senha do Ajudante no .env")
    r = httpx.post("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword",
                   params={"key": nuvem["apiKey"]}, headers={"Referer": config.AJUDANTE_URL}, timeout=20,
                   json={"email": email, "password": config.AJUDANTE_SENHA, "returnSecureToken": True})
    if r.status_code != 200:
        raise SemAjudante("o login do Ajudante não aceitou a senha do .env")
    dados = r.json()
    _login = (time.time() + int(dados.get("expiresIn", 3600)) - 120, dados["idToken"])
    return _login[1]


def _salvo_na_nuvem(cfg: dict) -> dict[str, dict]:
    """{grupo: {chave: valor}} do que ele mudou pelo site."""
    nuvem = cfg["firebase"]
    email = next(u["email"] for u in cfg["usuarios"] if u["id"] == config.AJUDANTE_USUARIO)
    url = (f"https://firestore.googleapis.com/v1/projects/{nuvem['projectId']}"
           "/databases/(default)/documents/dados")
    cabecalho = {"Authorization": f"Bearer {_token(nuvem, email)}"}
    salvo: dict[str, dict] = {}
    pagina = ""
    for _ in range(20):
        r = httpx.get(url, headers=cabecalho, timeout=20, params={"pageSize": 300, "pageToken": pagina})
        if r.status_code != 200:
            raise SemAjudante(f"a nuvem do Ajudante respondeu {r.status_code}")
        corpo = r.json()
        for doc in corpo.get("documents", []):
            campos = doc.get("fields", {})
            grupo = campos.get("grupo", {}).get("stringValue")
            chave = campos.get("chave", {}).get("stringValue")
            bruto = campos.get("valor", {}).get("stringValue")
            if not grupo or chave is None or not bruto:
                continue
            try:
                salvo.setdefault(grupo, {})[chave] = json.loads(bruto)
            except ValueError:
                pass
        pagina = corpo.get("nextPageToken", "")
        if not pagina:
            break
    return salvo


# Montagem dos prazos (igual ao montarEventos do site) ----------------------

def _montar(cur: dict, adicionadas: list, salvo: dict) -> list[dict]:
    ler = lambda grupo, chave, padrao=None: salvo.get(grupo, {}).get(chave, padrao)  # noqa: E731
    salvas = ler("extras", "universidades", []) or []
    ids_salvas = {s.get("id") for s in salvas}
    unis = cur.get("universidades", []) + [x for x in adicionadas if x.get("id") not in ids_salvas] + salvas
    por_id = {u["id"]: u for u in unis if u.get("id")}
    prazos: list[dict] = []

    def incluir(id_, p, uni):
        ev = {"id": id_, "data": p.get("data", ""), "tipo": p.get("tipo", ""), "texto": p.get("texto", ""),
              "aprox": bool(p.get("aprox")), "uni": (uni or {}).get("curto") or (uni or {}).get("nome") or ""}
        ajuste = ler("ajustesPrazo", id_)
        if ajuste:
            for campo in ("data", "texto", "tipo"):
                if ajuste.get(campo):
                    ev[campo] = ajuste[campo]
            if "aprox" in ajuste:
                ev["aprox"] = bool(ajuste["aprox"])
            if ajuste.get("oculto"):
                return
        ev["feito"] = bool(ler("prazosFeitos", id_, False))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", ev["data"]):
            prazos.append(ev)

    for u in unis:
        for i, p in enumerate(u.get("prazos") or []):
            incluir(f"{u['id']}:{i}", p, u)
    for i, p in enumerate(cur.get("eventosGerais") or []):
        incluir(f"geral:{i}", p, None)
    for p in ler("extras", "prazos", []) or []:
        if p.get("uniId") and p["uniId"] not in por_id:
            continue
        incluir(p.get("id", ""), p, por_id.get(p.get("uniId")))
    for chave, t in (salvo.get("tarefasPedidas") or {}).items():
        if isinstance(t, dict) and t.get("prazo"):
            quem = t.get("porNome") or "a família"
            prazos.append({"id": f"pedida:{chave}", "data": t["prazo"], "tipo": "tarefa", "aprox": False,
                           "texto": f"{t.get('texto', '').strip()} (pedido de {quem})",
                           "uni": (por_id.get(t.get("uniId")) or {}).get("curto", ""), "feito": bool(t.get("feita"))})
    prazos.sort(key=lambda p: p["data"])
    return prazos


def prazos() -> tuple[list[dict], str]:
    """Todos os prazos e, se a nuvem falhou, o motivo (aí "feito" e mudanças do site ficam de fora)."""
    global _cache
    with _trava:
        if _cache and time.monotonic() - _cache[0] < VALIDADE_S:
            return _cache[1], _cache[2]
        try:
            cfg = _js_para_python(_baixar("config-nuvem.js"), "CONFIG_NUVEM")
            cur = _js_para_python(_baixar("dados/curadoria.js"), "CURADORIA")
            adicionadas = _js_para_python(_baixar("dados/adicionadas.js"), "ADICIONADAS")
        except Exception as erro:
            if _cache:  # sem internet: fica com a última leitura
                return _cache[1], _cache[2]
            raise SemAjudante(f"não consegui abrir o site do Ajudante ({type(erro).__name__})") from erro
        erro_nuvem = ""
        try:
            salvo = _salvo_na_nuvem(cfg) if cfg.get("firebase") else {}
        except Exception as erro:
            salvo = {}
            erro_nuvem = str(erro) if isinstance(erro, SemAjudante) else f"nuvem fora do ar ({type(erro).__name__})"
        _cache = (time.monotonic(), _montar(cur, adicionadas, salvo), erro_nuvem)
        return _cache[1], _cache[2]


# Para o HUD, o briefing e a ferramenta ------------------------------------

def _dias_ate(p: dict, hoje: date) -> int:
    return (date.fromisoformat(p["data"]) - hoje).days


def atrasado(p: dict, hoje: date) -> bool:
    return not p["feito"] and p["tipo"] != "resultado" and -ATRASO_MAX_DIAS <= _dias_ate(p, hoje) < 0


def para_hud(hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    lista, erro = prazos()
    atrasados = [p for p in lista if atrasado(p, hoje)]
    proximos = [p for p in lista if not p["feito"] and _dias_ate(p, hoje) >= 0]
    item = lambda p: {"data": p["data"], "dias": _dias_ate(p, hoje), "texto": p["texto"], "uni": p["uni"],  # noqa: E731
                      "tipo": TIPOS.get(p["tipo"], p["tipo"]), "aprox": p["aprox"], "atrasado": atrasado(p, hoje)}
    return {"lista": [item(p) for p in atrasados + proximos][:12], "atrasados": len(atrasados), "erro": erro}


def _quando(p: dict, hoje: date) -> str:
    d = date.fromisoformat(p["data"])
    n = (d - hoje).days
    nome = {0: "hoje", 1: "amanhã", -1: "ontem"}.get(n) or f"{DIAS[d.weekday()]}, dia {d.day} de {MESES[d.month - 1]}"
    return nome + (" (data aproximada)" if p["aprox"] else "")


def _frase(p: dict, hoje: date) -> str:
    return f"{_quando(p, hoje)}: {p['uni'] + ', ' if p['uni'] else ''}{p['texto']}"


def texto_periodo(dias: int, hoje: date | None = None) -> str:
    """Atrasados + prazos de hoje até hoje+dias-1, em texto para o Claude ou para falar."""
    hoje = hoje or date.today()
    try:
        lista, erro = prazos()
    except SemAjudante as e:
        return f"Não consegui ler o Ajudante do Gustavo: {e}."
    fim = hoje + timedelta(days=max(1, dias) - 1)
    atrasados = [p for p in lista if atrasado(p, hoje)]
    no_periodo = [p for p in lista if not p["feito"] and hoje <= date.fromisoformat(p["data"]) <= fim]
    partes = []
    if atrasados:
        partes.append(f"Atrasados ({len(atrasados)}): " + "; ".join(_frase(p, hoje) for p in atrasados) + ".")
    ate = "até " + _quando({"data": fim.isoformat(), "aprox": False}, hoje)
    if no_periodo:
        rotulo = "de hoje" if dias <= 1 else "de hoje e amanhã" if dias == 2 else ate
        partes.append(f"Prazos {rotulo}: " + "; ".join(_frase(p, hoje) for p in no_periodo) + ".")
    else:
        rotulo = "para hoje" if dias <= 1 else "para hoje e amanhã" if dias == 2 else ate
        partes.append(f"Nenhum prazo pendente {rotulo}.")
    if erro:
        partes.append(f"Aviso: {erro}; os prazos já marcados como feitos no site podem aparecer.")
    return " ".join(partes)


def dias_ate_domingo(hoje: date | None = None) -> int:
    hoje = hoje or date.today()
    return 7 - hoje.weekday()
