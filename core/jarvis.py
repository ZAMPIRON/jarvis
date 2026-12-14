"""Jarvis Core, Fase 2: conversa por voz no notebook.

    python core\\jarvis.py          modo voz (padrão)
    python core\\jarvis.py --texto  modo texto, como na Fase 1
"""
import asyncio
import re
import sys
import unicodedata

import acoes
import comandos_locais
import config
from cerebro import PEDIDO_BRIEFING, Cerebro

PALAVRAS_CHAMADA = {"e", "ai", "ei", "hey", "oi", "fala", "jarvis", "ok", "olha"}
SAIR = re.compile(r"\b(pode (ir )?dormir|desligar jarvis|encerrar jarvis)\b")


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", texto).split())


def so_chamou(texto_norm: str) -> bool:
    """True quando a frase é só "E aí, Jarvis" / "Jarvis?", sem pedido."""
    return set(texto_norm.split()) <= PALAVRAS_CHAMADA


async def responder(cerebro: Cerebro, texto: str, falar) -> None:
    """Decide quem responde (local, briefing ou Claude) e fala cada trecho."""
    norm = normalizar(texto)

    # Ação esperando "confirma": decidido aqui, pelo que ELE disse, nunca pelo Claude.
    if acoes.tem_pendente():
        if acoes.NEGA.search(norm):
            await falar(f"{acoes.cancelar()} Como quiser, {config.NOME_USUARIO}.")
            return
        if acoes.CONFIRMA.search(norm):
            await falar(f"Confirmado. {await asyncio.to_thread(acoes.confirmar)}")
            return
        acoes.cancelar()  # ele pediu outra coisa: a ação antiga não vale mais

    acoes.nova_fala(norm)
    nota = acoes.tirar_nota()
    if "bom dia" in norm:
        pedido = f'{PEDIDO_BRIEFING}\n(Ele disse: "{texto}")'
    elif so_chamou(norm):
        await falar(f"Pois não, {config.NOME_USUARIO}?")
        return
    else:
        local = comandos_locais.responder(texto)
        if local:
            await falar(local)
            return
        pedido = texto
    if nota:
        pedido = f"(Nota do sistema: {nota})\n{pedido}"
    async for trecho in cerebro.perguntar(pedido):
        await falar(trecho)


async def modo_texto() -> None:
    cerebro = Cerebro()
    await cerebro.ligar()

    async def imprimir(t: str) -> None:
        print(f"Jarvis: {t}")

    print("Jarvis (texto). 'nova conversa' limpa o contexto, 'sair' encerra.\n")
    while True:
        try:
            pedido = (await asyncio.to_thread(input, "Você: ")).strip()
        except (EOFError, KeyboardInterrupt):
            break
        if pedido.lower() in {"sair", "desligar"}:
            break
        if pedido.lower() == "nova conversa":
            await cerebro.nova_conversa()
            print("Jarvis: Contexto limpo.")
            continue
        if pedido:
            await responder(cerebro, pedido, imprimir)
            print()
    await cerebro.desligar()


async def modo_voz() -> None:
    from voz import Boca, Ouvido, bip  # só carrega áudio no modo voz

    boca, ouvido, cerebro = Boca(), Ouvido(), Cerebro()
    await cerebro.ligar()

    async def falar(t: str) -> None:
        print(f"Jarvis: {t}")
        await asyncio.to_thread(boca.falar, t)

    await falar(f"Jarvis online, {config.NOME_USUARIO}.")
    print('\nDiga "E aí, Jarvis" ou "Bom dia, Jarvis". Ctrl+C encerra.\n')
    ouvido.descartar_audio()

    while True:
        antes = await asyncio.to_thread(ouvido.esperar_wake_word)
        bip()
        print("[ouvindo]")
        texto = await asyncio.to_thread(ouvido.transcrever, antes, 5000)

        # Conversa continuada: depois de responder, escuta mais um pedido sem precisar do nome.
        while texto:
            print(f"Você: {texto}")
            norm = normalizar(texto)
            if SAIR.search(norm):
                await falar(f"Até logo, {config.NOME_USUARIO}.")
                await cerebro.desligar()
                return
            if "nova conversa" in norm:
                await cerebro.nova_conversa()
                await falar("Contexto limpo.")
            else:
                await responder(cerebro, texto, falar)
            ouvido.descartar_audio()
            print("[ouvindo continuação]")
            texto = await asyncio.to_thread(ouvido.transcrever, [], 7000)

        ouvido.descartar_audio()
        print("[aguardando 'Jarvis']")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        asyncio.run(modo_texto() if "--texto" in sys.argv else modo_voz())
    except KeyboardInterrupt:
        print("\nJarvis desligado.")
