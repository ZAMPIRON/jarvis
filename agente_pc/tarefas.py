"""Fila de tarefas demoradas do PC (Fase 5). Roda uma por vez, em segundo plano.

Tarefas: baixar arquivo, organizar Downloads, compactar pasta, copiar pasta (inclusive para HD
externo) e limpeza de temporários. Ao terminar, chama o aviso (tela do PC + fala no notebook).
"""
import itertools
import os
import re
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx
import psutil

import notebook  # core/notebook.py: mesmas regras de segurança de arquivos

DOWNLOADS = notebook.CASA / "Downloads"
CATEGORIAS = {
    "Imagens": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".heic"},
    "PDFs": {".pdf"},
    "Documentos": {".doc", ".docx", ".odt", ".txt", ".rtf", ".md", ".ppt", ".pptx"},
    "Planilhas": {".xls", ".xlsx", ".csv", ".ods"},
    "Instaladores": {".exe", ".msi", ".msix", ".appx"},
    "Compactados": {".zip", ".rar", ".7z", ".tar", ".gz", ".iso"},
    "Vídeos": {".mp4", ".mkv", ".avi", ".mov", ".webm"},
    "Músicas": {".mp3", ".wav", ".flac", ".m4a", ".ogg"},
}
INCOMPLETOS = {".part", ".crdownload", ".tmp", ".download", ".partial"}


@dataclass
class Tarefa:
    id: int
    descricao: str
    funcao: Callable[[], str] = field(repr=False)
    estado: str = "na fila"
    resultado: str = ""


class Fila:
    def __init__(self, ao_terminar: Callable[[Tarefa], None]) -> None:
        self._ids = itertools.count(1)
        self._tarefas: list[Tarefa] = []
        self._tem_trabalho = threading.Condition()
        self._ao_terminar = ao_terminar
        threading.Thread(target=self._trabalhar, daemon=True).start()

    def adicionar(self, descricao: str, funcao: Callable[[], str]) -> Tarefa:
        t = Tarefa(next(self._ids), descricao, funcao)
        with self._tem_trabalho:
            self._tarefas.append(t)
            self._tarefas = self._tarefas[-30:]  # guarda só as últimas
            self._tem_trabalho.notify()
        return t

    def resumo(self) -> str:
        if not self._tarefas:
            return "Nenhuma tarefa no PC."
        return "\n".join(f"#{t.id} {t.descricao}: {t.estado}" + (f" ({t.resultado})" if t.resultado else "")
                         for t in self._tarefas[-8:])

    def lista(self) -> list[dict]:
        """Para o HUD do notebook: as últimas tarefas, mais recente por último."""
        return [{"id": t.id, "descricao": t.descricao, "estado": t.estado, "resultado": t.resultado}
                for t in self._tarefas[-6:]]

    def _trabalhar(self) -> None:
        while True:
            with self._tem_trabalho:
                while not (t := next((x for x in self._tarefas if x.estado == "na fila"), None)):
                    self._tem_trabalho.wait()
                t.estado = "rodando"
            try:
                t.resultado = t.funcao()
                t.estado = "pronta"
            except PermissionError as erro:
                t.resultado, t.estado = f"Bloqueado: {erro}.", "falhou"
            except Exception as erro:
                t.resultado, t.estado = f"{type(erro).__name__}: {erro}", "falhou"
            print(f"[tarefa #{t.id}] {t.estado}: {t.resultado}")
            self._ao_terminar(t)


# Ajudantes -----------------------------------------------------------------

def _nome_livre(destino: Path) -> Path:
    """Se já existir, devolve 'nome (2).ext', 'nome (3).ext'... Nunca sobrescreve."""
    if not destino.exists():
        return destino
    for n in itertools.count(2):
        candidato = destino.with_name(f"{destino.stem} ({n}){destino.suffix}")
        if not candidato.exists():
            return candidato


def _tamanho(n: float) -> str:
    for unidade in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unidade == "GB":
            return f"{n:.0f} {unidade}" if unidade == "bytes" else f"{n:.1f} {unidade}"
        n /= 1024


def _destino_copia(destino: str) -> Path:
    """Destino na pasta do usuário, ou na raiz/pastas de outro disco (HD externo, pendrive)."""
    p = Path(destino)
    sistema = Path(os.environ.get("SystemDrive", "C:") + "\\").drive.upper()
    if p.is_absolute() and p.drive.upper() != sistema:
        discos = {Path(d.mountpoint).drive.upper() for d in psutil.disk_partitions()}
        if p.drive.upper() not in discos:
            raise PermissionError(f"não achei o disco {p.drive}")
        return p
    return notebook._seguro(destino)


# Tarefas -------------------------------------------------------------------

def baixar(url: str, pasta: str = "") -> str:
    if urlparse(url).scheme not in {"http", "https"}:
        raise PermissionError("só baixo links http ou https")
    destino_pasta = notebook._seguro(pasta) if pasta else DOWNLOADS
    with httpx.stream("GET", url, follow_redirects=True, timeout=30) as r:
        r.raise_for_status()
        nome = ""
        if m := re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', r.headers.get("content-disposition", "")):
            nome = unquote(m.group(1))
        nome = nome or unquote(Path(urlparse(str(r.url)).path).name) or "download"
        nome = re.sub(r'[<>:"/\\|?*]', "_", nome)[:150]
        final = _nome_livre(destino_pasta / nome)
        parcial = final.with_name(final.name + ".part")
        with open(parcial, "wb") as arq:
            for pedaco in r.iter_bytes(1 << 20):
                arq.write(pedaco)
    parcial.rename(final)
    return f"Baixei {final.name} ({_tamanho(final.stat().st_size)}) em {final.parent.name}."


def organizar_downloads() -> str:
    """Separa os arquivos soltos de Downloads em pastas por tipo. Guarda um registro para desfazer."""
    movidos: dict[str, int] = {}
    registro = []
    agora = time.time()
    for arq in DOWNLOADS.iterdir():
        if not arq.is_file() or arq.name.startswith((".", "~", "_jarvis")) or arq.name.lower() == "desktop.ini":
            continue
        if arq.suffix.lower() in INCOMPLETOS or agora - arq.stat().st_mtime < 120:
            continue  # pode estar baixando ainda
        pasta = next((c for c, exts in CATEGORIAS.items() if arq.suffix.lower() in exts), "Outros")
        destino = _nome_livre(DOWNLOADS / pasta / arq.name)
        destino.parent.mkdir(exist_ok=True)
        try:
            shutil.move(str(arq), str(destino))
        except OSError:
            continue  # arquivo aberto em outro programa
        movidos[pasta] = movidos.get(pasta, 0) + 1
        registro.append(f"{destino}\t->\t{arq}")
    if not movidos:
        return "A pasta Downloads já estava organizada."
    with open(DOWNLOADS / "_jarvis_organizacao.txt", "a", encoding="utf-8") as log:
        log.write(f"# {time.strftime('%d/%m/%Y %H:%M')} (onde está agora -> onde estava)\n")
        log.write("\n".join(registro) + "\n")
    partes = ", ".join(f"{n} em {p}" for p, n in sorted(movidos.items(), key=lambda x: -x[1]))
    return f"Organizei {sum(movidos.values())} arquivos de Downloads: {partes}."


def compactar(caminho: str) -> str:
    origem = notebook._seguro(caminho)
    if not origem.exists():
        return f"Não achei {origem.name}."
    destino = _nome_livre(origem.with_suffix(".zip") if origem.is_file() else origem.parent / f"{origem.name}.zip")
    if origem.is_dir():
        shutil.make_archive(str(destino.with_suffix("")), "zip", root_dir=origem)
    else:
        import zipfile
        with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(origem, origem.name)
    return f"Compactei {origem.name} em {destino.name} ({_tamanho(destino.stat().st_size)})."


def copiar(origem: str, destino: str) -> str:
    o = notebook._seguro(origem)
    if not o.exists():
        return f"Não achei {o.name}."
    d = _destino_copia(destino)
    if d.exists() and d.is_dir():
        d = d / o.name
    d = _nome_livre(d)
    d.parent.mkdir(parents=True, exist_ok=True)
    if o.is_dir():
        shutil.copytree(o, d)
    else:
        shutil.copy2(o, d)
    return f"Copiei {o.name} para {d}."


def _temporarios(dias: int = 2) -> list[Path]:
    limite = time.time() - dias * 86400
    arquivos = []
    for atual, _, nomes in os.walk(tempfile.gettempdir()):
        for nome in nomes:
            p = Path(atual) / nome
            try:
                if p.stat().st_mtime < limite:
                    arquivos.append(p)
            except OSError:
                pass
    return arquivos


def estimar_limpeza() -> str:
    arqs = _temporarios()
    total = sum(p.stat().st_size for p in arqs if p.exists())
    return f"{len(arqs)} arquivos temporários com mais de 2 dias, cerca de {_tamanho(total)}."


def limpeza() -> str:
    """Apaga de vez só arquivos TEMPORÁRIOS do usuário com mais de 2 dias (exceção combinada,
    sempre com confirmação). Arquivos em uso são pulados."""
    liberado, apagados = 0, 0
    for p in _temporarios():
        try:
            tamanho = p.stat().st_size
            p.unlink()
            liberado += tamanho
            apagados += 1
        except OSError:
            pass
    for atual, pastas, _ in os.walk(tempfile.gettempdir(), topdown=False):
        for pasta in pastas:
            try:
                (Path(atual) / pasta).rmdir()  # só some se ficou vazia
            except OSError:
                pass
    return f"Limpeza feita: apaguei {apagados} temporários e liberei {_tamanho(liberado)}."
