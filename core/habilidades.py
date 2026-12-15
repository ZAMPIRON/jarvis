"""Habilidades criadas por voz (Fase 7): escrever, fiscalizar, testar, instalar, desfazer.

Cada habilidade é UM arquivo em habilidades/; o código principal nunca é alterado por voz.
Formato: NOME, DESCRICAO, PARAMETROS {nome: "texto"|"inteiro"|"numero"|"simnao"}, TESTE, executar(args).
O fiscal (verificar) limita imports e nomes. Ele reduz o risco, mas não é uma caixa de areia perfeita:
por isso a instalação sempre depende do "confirma" dele.
"""
import ast
import asyncio
import importlib.util
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import config

PASTA = config.RAIZ / "habilidades"
RASCUNHO = config.RAIZ / "dados" / "habilidade_pendente.py"
MARCA = config.RAIZ / "dados" / "habilidade_nova.txt"  # some quando o Jarvis religa sem erro
reiniciar = False

IMPORTS = {"math", "random", "datetime", "time", "json", "re", "unicodedata", "statistics", "string",
           "decimal", "fractions", "calendar", "zoneinfo", "html", "collections", "itertools",
           "typing", "urllib.parse", "httpx", "kit"}
NOMES_PROIBIDOS = {"eval", "exec", "compile", "open", "getattr", "setattr", "delattr", "globals",
                   "locals", "vars", "input", "breakpoint", "memoryview"}
ATRIBUTOS_PROIBIDOS = {"os", "sys", "subprocess", "builtins", "modules", "system", "popen", "environ",
                       "getenv", "importlib", "shutil", "pathlib", "codecs", "inspect", "ctypes",
                       "socket", "open"}
ASSUNTO_PROIBIDO = re.compile(
    r"senha|password|\bbanco|\bbank|\bpix\b|pagamento|pagar|payment|paypal|cartao|credit.?card|cvv|"
    r"boleto|\btoken\b|\.env\b|credencia|formatar|apagar|deletar|excluir|whatsapp")
ENDERECO_LOCAL = re.compile(r"localhost|127\.0\.|0\.0\.0\.0|192\.168\.|\b10\.\d+\.|\b100\.\d+\.|"
                            r"//(gu|lenovo-paula)\b|:876\d|file:")


def _sem_acento(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


def verificar(codigo: str) -> list[str]:
    """Fiscal: devolve os problemas encontrados (lista vazia = passou)."""
    if len(codigo) > 8000:
        return ["código grande demais"]
    try:
        arvore = ast.parse(codigo)
    except SyntaxError as erro:
        return [f"erro de sintaxe na linha {erro.lineno}"]
    problemas = []
    texto = _sem_acento(codigo)
    if m := ASSUNTO_PROIBIDO.search(texto):
        problemas.append(f"assunto bloqueado: {m.group()}")
    if m := ENDERECO_LOCAL.search(texto):
        problemas.append(f"endereço da rede local: {m.group()}")
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            problemas += [f"import não permitido: {a.name}" for a in no.names if a.name not in IMPORTS]
        elif isinstance(no, ast.ImportFrom):
            if no.level or no.module not in IMPORTS:
                problemas.append(f"import não permitido: {no.module}")
            problemas += [f"import não permitido: {a.name}" for a in no.names
                          if a.name == "*" or a.name.startswith("_") or a.name in ATRIBUTOS_PROIBIDOS]
        elif isinstance(no, ast.Name) and (no.id in NOMES_PROIBIDOS or no.id.startswith("__")):
            problemas.append(f"nome não permitido: {no.id}")
        elif isinstance(no, ast.Attribute) and (no.attr.startswith("_") or no.attr in ATRIBUTOS_PROIBIDOS):
            problemas.append(f"atributo não permitido: {no.attr}")
        elif isinstance(no, ast.Constant) and isinstance(no.value, str) and "__" in no.value:
            problemas.append("texto com __ não permitido")
    definidos = {t.id for no in arvore.body if isinstance(no, ast.Assign)
                 for t in no.targets if isinstance(t, ast.Name)}
    definidos |= {no.name for no in arvore.body if isinstance(no, ast.FunctionDef)}
    problemas += [f"falta {n}" for n in ("NOME", "DESCRICAO", "PARAMETROS", "TESTE", "executar")
                  if n not in definidos]
    return problemas


def _importar(arquivo: Path):
    spec = importlib.util.spec_from_file_location(f"habilidade_{arquivo.stem}", arquivo)
    modulo = importlib.util.module_from_spec(spec)
    exec_codigo = compile(arquivo.read_text(encoding="utf-8"), str(arquivo), "exec")  # sem .pyc
    exec(exec_codigo, modulo.__dict__)
    return modulo


def carregar() -> list:
    """Habilidades instaladas. Uma com problema é pulada, nunca derruba o Jarvis."""
    boas = []
    for arquivo in sorted(PASTA.glob("*.py")):
        try:
            if problemas := verificar(arquivo.read_text(encoding="utf-8")):
                raise ValueError("; ".join(problemas))
            boas.append(_importar(arquivo))
        except Exception as erro:
            print(f"[habilidade] {arquivo.name} ignorada: {erro}")
    return boas


def testar(arquivo: Path) -> str:
    """Roda a habilidade com o exemplo TESTE, em outro processo, sem os segredos no ambiente."""
    ambiente = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH", "TEMP", "TMP") if k in os.environ}
    ambiente |= {"JARVIS_TESTE": "1", "PYTHONUTF8": "1"}
    r = subprocess.run([sys.executable, __file__, "--testar", str(arquivo)], capture_output=True,
                       encoding="utf-8", timeout=40, env=ambiente)
    if r.returncode:
        raise RuntimeError((r.stderr.strip().splitlines() or ["falhou"])[-1][:300])
    return r.stdout.strip()[:600]


PEDIDO = """Escreva uma habilidade para o assistente Jarvis em Python 3.14. Pedido do usuário:
{pedido}

Responda SOMENTE com um bloco de código Python, neste formato:
NOME = "nome_curto_sem_acento"   # só letras minúsculas e _
DESCRICAO = "o que faz, em uma frase, em português"
PARAMETROS = {{"cidade": "texto"}}   # tipos: texto, inteiro, numero, simnao. Pode ser {{}}
TESTE = {{"cidade": "Jundiaí"}}      # exemplo válido para testar
def executar(args):
    return "resposta em texto, curta, para ser falada"

Regras: imports só entre {imports}. Para internet use httpx.get com timeout=10, em APIs públicas
e gratuitas, sem chave. Para agir no computador use somente kit.abrir_site(url), kit.abrir_app(nome)
e kit.avisar_pc(texto). Proibido: arquivos, processos, senhas, bancos, pagamentos, apagar qualquer
coisa. Não use nomes começando com _. Se o pedido não for possível dentro dessas regras, responda só
a palavra IMPOSSIVEL e o motivo em uma frase."""


async def _pedir_ao_claude_code(texto: str) -> str:
    from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, RateLimitEvent, ResultMessage,
                                  TextBlock, query)

    import uso_ia

    opcoes = ClaudeAgentOptions(model=config.MODELO_PADRAO, tools=[], setting_sources=[], max_turns=1)
    partes = []
    async for msg in query(prompt=texto, options=opcoes):
        if isinstance(msg, AssistantMessage):
            partes += [b.text for b in msg.content if isinstance(b, TextBlock)]
        elif isinstance(msg, ResultMessage):
            uso_ia.registrar(msg.usage, "habilidade")
        elif isinstance(msg, RateLimitEvent):
            uso_ia.registrar_limite(msg.rate_limit_info)
    return "".join(partes)


async def criar(pedido: str) -> tuple[bool, str]:
    """Escreve e testa. Devolve (pronta para instalar?, o que o Jarvis deve falar)."""
    if m := ASSUNTO_PROIBIDO.search(_sem_acento(pedido)):
        return False, f"Essa eu não faço: envolve assunto bloqueado ({m.group()})."
    mensagem = PEDIDO.format(pedido=pedido, imports=", ".join(sorted(IMPORTS)))
    erro = ""
    for _ in range(2):  # segunda chance com o erro da primeira
        resposta = await _pedir_ao_claude_code(mensagem + (f"\nA tentativa anterior falhou: {erro}" if erro else ""))
        bloco = re.search(r"```(?:python)?\n(.*?)```", resposta, re.DOTALL)
        if not bloco:
            motivo = resposta.replace("IMPOSSIVEL", "").strip(" .:-\n")[:250]
            return False, f"Não dá para criar essa habilidade. {motivo}"
        codigo = bloco.group(1)
        if problemas := verificar(codigo):
            erro = "; ".join(problemas[:5])
            continue
        RASCUNHO.parent.mkdir(exist_ok=True)
        RASCUNHO.write_text(codigo, encoding="utf-8")
        try:
            saida = await asyncio.to_thread(testar, RASCUNHO)
            dados = json.loads(saida)
        except Exception as e:
            erro = str(e)
            continue
        nome = dados["nome"]
        if not re.fullmatch(r"[a-z][a-z0-9_]{2,30}", nome) or (PASTA / f"{nome}.py").exists():
            erro = f"o nome {nome} é inválido ou já existe; escolha outro"
            continue
        sites = sorted(set(re.findall(r"https?://([^/\s\"'?{}]+)", codigo)))
        acessa = f" Ela acessa a internet em: {', '.join(sites)}." if sites else " Ela não acessa sites fixos."
        usa = [f for f in ("abrir_site", "abrir_app", "avisar_pc") if f in codigo]
        mexe = f" No computador ela usa: {', '.join(usa).replace('_', ' ')}." if usa else ""
        return True, (f"Vou instalar a habilidade {nome.replace('_', ' ')}: {dados['descricao']}{acessa}{mexe} "
                      f"No teste ela respondeu: {dados['resultado']} Diga confirma para instalar, ou não.")
    return False, f"Tentei duas vezes e não passou no teste: {erro[:200]}. Nada foi instalado."


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=config.RAIZ, capture_output=True, encoding="utf-8",
                          errors="replace", timeout=90, env=os.environ | {"GIT_TERMINAL_PROMPT": "0"})


def _publicar() -> str:
    """Envia o main, só se nenhum arquivo secreto estiver nos commits que vão subir."""
    if _git("branch", "--show-current").stdout.strip() != "main":
        return " Não enviei ao GitHub porque o projeto não está no ramo main."
    segredos = re.compile(r"(^|/)(\.env|credentials\.json|token\.json|credenciais_google\.json|"
                          r"token_\w+\.json|jarvis\.db)$|\.venv/")
    vao = _git("log", "--name-only", "--format=", "origin/main..main").stdout.splitlines()
    if any(segredos.search(a) for a in vao):
        return " Não enviei ao GitHub: havia um arquivo secreto na fila."
    if _git("push", "origin", "main").returncode:
        return " Ficou salvo no notebook, mas o envio ao GitHub falhou."
    return " Enviei ao GitHub."


def instalar() -> str:
    """Só chamada depois do 'confirma'. Qualquer erro volta para como estava."""
    global reiniciar
    codigo = RASCUNHO.read_text(encoding="utf-8")
    if verificar(codigo):
        return "O rascunho mudou e não passou no fiscal. Nada foi instalado."
    nome = json.loads(testar(RASCUNHO))["nome"]
    destino = PASTA / f"{nome}.py"
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,30}", nome) or destino.exists():
        return "Nome inválido ou já usado. Nada foi instalado."
    PASTA.mkdir(exist_ok=True)
    destino.write_text(codigo, encoding="utf-8")
    relativo = f"habilidades/{nome}.py"
    try:
        checagem = subprocess.run([sys.executable, str(config.RAIZ / "core" / "jarvis.py"), "--checar"],
                                  capture_output=True, encoding="utf-8", errors="replace", timeout=90)
        if checagem.returncode:
            raise RuntimeError("o Jarvis não abriu com a habilidade")
        if _git("add", "--", relativo).returncode or _git(
                "commit", "-m", f"Habilidade por voz: {nome}", "--", relativo).returncode:
            raise RuntimeError("o commit falhou")
    except Exception as erro:
        _git("rm", "--cached", "-q", "--ignore-unmatch", "--", relativo)
        destino.unlink(missing_ok=True)
        return f"Deu erro ({erro}). Voltei para a versão anterior."
    MARCA.write_text(nome, encoding="utf-8")
    RASCUNHO.unlink(missing_ok=True)
    reiniciar = True
    return f"Instalei a habilidade {nome.replace('_', ' ')}.{_publicar()} Vou reiniciar."


def desfazer() -> str:
    """Chamada pelo .bat quando o Jarvis não religa depois de instalar."""
    nome = MARCA.read_text(encoding="utf-8").strip()
    MARCA.unlink()
    relativo = f"habilidades/{nome}.py"
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,30}", nome) or not (PASTA / f"{nome}.py").exists():
        return "Nada para desfazer."
    _git("rm", "-q", "--", relativo)
    _git("commit", "-m", f"Desfaz a habilidade {nome}", "--", relativo)
    return f"Removi a habilidade {nome}.{_publicar()}"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "--testar":
        h = _importar(Path(sys.argv[2]))
        assert set(h.TESTE) <= set(h.PARAMETROS), "TESTE usa parâmetro que não existe"
        resultado = h.executar(dict(h.TESTE))
        assert isinstance(resultado, str) and resultado.strip(), "executar precisa devolver texto"
        print(json.dumps({"nome": h.NOME, "descricao": h.DESCRICAO, "resultado": resultado[:300]},
                         ensure_ascii=False))
    elif sys.argv[1] == "--desfazer" and MARCA.exists():
        print(desfazer())
