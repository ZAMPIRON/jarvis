"""Jarvis Core, Fase 2: conversa por voz no notebook.

    python core\\jarvis.py          modo voz (padrão)
    python core\\jarvis.py --texto  modo texto, como na Fase 1
"""
import asyncio
import re
import sys
import unicodedata

import queue
import threading
import time
from datetime import datetime

import acoes
import agua
import comandos_locais
import config
import habilidades
import hud
import memoria
import noite
import servidor_local
from cerebro import PEDIDO_BRIEFING, Cerebro

PALAVRAS_CHAMADA = {"e", "ai", "ei", "hey", "oi", "fala", "jarvis", "ok", "olha"}
SAIR = re.compile(r"\b(desligar jarvis|desliga o jarvis|encerrar jarvis|encerra o jarvis)\b")  # "pode dormir" = modo noite


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", texto).split())


def so_chamou(texto_norm: str) -> bool:
    """True quando a frase é só "E aí, Jarvis" / "Jarvis?", sem pedido."""
    return set(texto_norm.split()) <= PALAVRAS_CHAMADA


async def responder(cerebro: Cerebro, texto: str, falar, no_pc: bool = False) -> None:
    """Decide quem responde (local, briefing ou Claude) e fala cada trecho.
    no_pc: ele chamou pelo atalho Ctrl+Alt+J, então está sentado no PC principal."""
    norm = normalizar(texto)
    hud.pergunta(texto)
    hud.orbe("pensando")
    memoria.ouviu(texto)

    # Ação esperando "confirma": decidido aqui, pelo que ELE disse, nunca pelo Claude.
    if acoes.tem_pendente():
        if acoes.NEGA.search(norm):
            await falar(f"{acoes.cancelar()} Como quiser, {config.NOME_USUARIO}.")
            return
        if acoes.confirma(norm):
            await falar(f"Confirmado. {await asyncio.to_thread(acoes.confirmar)}")
            return
        acoes.cancelar()  # ele pediu outra coisa: a ação antiga não vale mais

    # Modo noite, decidido aqui pelo que ele disse (sem gastar o Claude)
    if noite.pediu_dormir(norm):
        await falar(await asyncio.to_thread(noite.despedida))
        await asyncio.to_thread(ir_dormir)
        return
    briefing = False
    if noite.dormindo() and noite.pediu_acordar(norm):
        await asyncio.to_thread(acordar_de_vez)
        briefing = True

    if (sobre_agua := agua.responder(norm)):  # resolvido aqui, sem gastar o Claude
        await falar(sobre_agua)
        return

    nota = acoes.tirar_nota()

    # Só a fala DELE aciona isto (não é ferramenta do Claude: e-mail ou página não conseguem).
    if "nova habilidade" in norm:
        detalhe = re.split(r"nova habilidade[\s:,.\-]*", texto, maxsplit=1, flags=re.IGNORECASE)[-1]
        if len(detalhe.split()) < 3:
            await falar("Diga: nova habilidade, e em seguida o que ela deve fazer.")
            return
        await falar("Vou escrever e testar. Um momento.")
        try:
            pronta, fala = await habilidades.criar(detalhe)
        except Exception as erro:
            pronta, fala = False, f"Não consegui criar agora ({type(erro).__name__}). Nada mudou."
        if pronta:
            acoes.executar_ou_pedir("habilidade", "instalar a habilidade nova", habilidades.instalar)
        await falar(fala)
        return
    origem = "conversa"
    if briefing or "bom dia" in norm:
        pedido = f'{PEDIDO_BRIEFING}\n(Ele disse: "{texto}")'
        origem = "briefing"
    elif so_chamou(norm):
        await falar(f"Pois não, {config.NOME_USUARIO}?")
        return
    else:
        local = await asyncio.to_thread(comandos_locais.responder, texto)  # prazos podem ir à internet
        if local:
            await falar(local)
            return
        pedido = texto
    if no_pc:
        pedido = ("(Nota do sistema: ele chamou pelo atalho do PC principal e está lá agora; "
                  "ações sem lugar dito são no PC, onde='pc'.)\n" + pedido)
    if nota:
        pedido = f"(Nota do sistema: {nota})\n{pedido}"
    async for trecho in cerebro.perguntar(f"{_agora()}\n{pedido}", origem):
        await falar(trecho)


def ir_dormir() -> None:
    """Depois da despedida: anota a hora, cala água e HUD e apaga a tela (sem suspender nem bloquear)."""
    noite.entrar()
    hud.dormir()
    time.sleep(1.5)
    noite.apagar_tela()
    print("[noite] modo noite: tela apagada, só escutando 'Jarvis'.")


def acordar_de_vez() -> None:
    noite.sair()
    noite.ligar_tela()
    hud.acordar()
    print("[noite] bom dia: tudo ligado de novo.")


async def entregar_guardados(cerebro: Cerebro, falar) -> None:
    """Lembretes, rotinas e avisos do PC que esperaram a noite passar."""
    for evento, texto in noite.pegar_guardados():
        if evento == "rotina":
            await rodar_rotina(cerebro, texto, falar)
        else:
            await falar(f"Durante a noite chegou: {texto}")


def _agora() -> str:
    d = datetime.now()
    return f"(Nota do sistema: agora é {memoria.DIAS[d.weekday()]}, {d:%Y-%m-%d %H:%M}.)"


async def rodar_rotina(cerebro: Cerebro, tarefa: str, falar) -> None:
    """Rotina disparada pelo relógio. Não passa por responder(): o texto dela nunca vale como
    "confirma", e apagar ou enviar e-mail continuam esperando ele confirmar."""
    memoria.esquecer_falas()
    acoes.cancelar()
    hud.pergunta(f"Rotina: {tarefa}")
    hud.orbe("pensando")
    pedido = (f"{_agora()}\n(Nota do sistema: está na hora de uma rotina que ele criou. Faça e avise "
              f"em uma frase.)\n{tarefa}")
    async for trecho in cerebro.perguntar(pedido, "rotina"):
        await falar(trecho)


async def modo_texto() -> None:
    cerebro = Cerebro()
    await cerebro.ligar()

    async def imprimir(t: str) -> None:
        print(f"Jarvis: {t}")
        hud.resposta(t)

    loop = asyncio.get_running_loop()

    def recado(evento: str, texto: str) -> None:
        if noite.deixar_para_manha(evento, texto):
            print(f"\n[noite] guardado para o bom dia: {texto}\nVocê: ", end="", flush=True)
            return
        if evento == "aviso":
            hud.pergunta("")
            hud.resposta(texto)
            print(f"\n[aviso] {texto}\nVocê: ", end="", flush=True)
        elif evento == "agua":
            if frase := agua.avisar():
                hud.pergunta("")
                hud.resposta(frase)
                print(f"\nJarvis: {frase}\nVocê: ", end="", flush=True)
        elif evento == "rotina":
            asyncio.run_coroutine_threadsafe(rodar_rotina(cerebro, texto, imprimir), loop)
        else:
            print("\n[atalho Ctrl+Alt+J: no modo texto é só digitar aqui]\nVocê: ", end="", flush=True)

    servidor_local.iniciar(recado)
    hud.iniciar(abrir_tela=False)  # no modo texto o painel fica disponível, sem tela cheia
    memoria.iniciar_relogio(recado)
    agua.iniciar_relogio(recado)
    habilidades.MARCA.unlink(missing_ok=True)  # ligou sem erro: a habilidade nova fica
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
            if not noite.dormindo():
                await entregar_guardados(cerebro, imprimir)
            hud.orbe("aguardando")
            print()
        if habilidades.reiniciar:
            break
    await cerebro.desligar()


async def modo_voz() -> None:
    from voz import Boca, Ouvido, bip  # só carrega áudio no modo voz

    boca, ouvido, cerebro = Boca(), Ouvido(), Cerebro()
    await cerebro.ligar()

    async def falar(t: str, alto: bool = False) -> None:
        print(f"Jarvis: {t}")
        hud.resposta(t)
        hud.orbe("falando")
        volume = config.NOITE_VOLUME if noite.dormindo() and not alto else None  # à noite, baixinho
        await asyncio.to_thread(boca.falar, t, volume=volume)
        hud.orbe("pensando")  # pode vir mais um trecho; quem chamou decide o próximo estado

    # Recados do PC chegam numa thread: guardam na fila e interrompem a espera do "Jarvis".
    recados: queue.Queue[tuple[str, str]] = queue.Queue()

    def recado(evento: str, texto: str) -> None:
        recados.put((evento, texto))
        ouvido.interromper()

    servidor_local.iniciar(recado)
    hud.iniciar(abrir_tela=config.ABRIR_HUD, dormindo=noite.dormindo())
    habilidades.MARCA.unlink(missing_ok=True)  # ligou sem erro: a habilidade nova fica
    if noite.dormindo():  # reiniciou de noite: volta dormindo, em silêncio
        print("[noite] liguei no modo noite: tela apagada, só escutando 'Jarvis'.")
        await asyncio.to_thread(noite.apagar_tela)
    else:
        await falar(f"Jarvis online, {config.NOME_USUARIO}.")
    print('\nDiga "E aí, Jarvis" ou "Bom dia, Jarvis" (ou Ctrl+Alt+J no PC). Ctrl+C encerra.\n')
    ouvido.descartar_audio()
    memoria.iniciar_relogio(recado)
    agua.iniciar_relogio(recado)

    async def lembrar_agua() -> None:
        """Fala o aviso e escuta a resposta sem precisar de "Jarvis". Só chega aqui entre conversas."""
        frase = agua.avisar()
        if not frase:
            return
        hud.pergunta("")
        await falar(frase)
        ouvido.descartar_audio()
        hud.orbe("ouvindo")
        comeco = await asyncio.to_thread(ouvido.esperar_voz, 12)
        if comeco is not None:
            texto = await asyncio.to_thread(ouvido.transcrever, comeco, 3000)
            print(f"Você: {texto}")
            norm = normalizar(texto)
            # Sem "Jarvis", só vale resposta sobre água (TV ou conversa alheia são ignoradas)
            if resposta := agua.responder(norm):
                await falar(resposta)
            elif "jarvis" in norm and not so_chamou(norm):
                await responder(cerebro, texto, falar)
        ouvido.descartar_audio()

    volta_a_dormir: threading.Timer | None = None

    def apagar_de_novo() -> None:
        """Chamado só no modo noite, alguns minutos depois de ele chamar o Jarvis de madrugada."""
        if noite.dormindo():
            hud.dormir()
            noite.apagar_tela()
            print("[noite] sem uso: tela apagada de novo.")

    while True:
        hud.orbe("aguardando")
        antes = await asyncio.to_thread(ouvido.esperar_wake_word)
        no_pc = False
        if antes is None:  # interrompido por um recado do PC
            acordou = False
            while not recados.empty():
                evento, texto_recado = recados.get_nowait()
                if noite.deixar_para_manha(evento, texto_recado):
                    print(f"[noite] guardado para o bom dia: {texto_recado}")
                    continue
                if evento == "noite_volta":
                    await asyncio.to_thread(apagar_de_novo)
                elif evento == "aviso":
                    hud.pergunta("")
                    alarme = noite.dormindo()  # à noite só chega aqui o que é alarme: volume normal
                    if alarme:
                        bip()
                    await falar(f"{config.NOME_USUARIO.capitalize()}, {texto_recado}", alto=alarme)
                elif evento == "agua":
                    await lembrar_agua()
                elif evento == "rotina":
                    await rodar_rotina(cerebro, texto_recado, falar)
                else:
                    acordou = True
            ouvido.descartar_audio()
            if not acordou:
                continue
            antes, no_pc = [], True
        if volta_a_dormir:  # chamou de novo: o relógio para apagar recomeça no fim da conversa
            volta_a_dormir.cancel()
            volta_a_dormir = None
        if noite.dormindo():  # chamou de madrugada: acende, atende baixinho e depois apaga sozinho
            await asyncio.to_thread(noite.ligar_tela)
            hud.acordar()
            bip(suave=True)
        else:
            bip()
        hud.orbe("ouvindo")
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
                await responder(cerebro, texto, falar, no_pc)
            if habilidades.reiniciar:
                await cerebro.desligar()
                return
            if noite.pediu_dormir(norm):  # acabou de dar boa noite: não fica escutando a TV
                break
            ouvido.descartar_audio()
            hud.orbe("ouvindo")
            print("[ouvindo continuação]")
            texto = await asyncio.to_thread(ouvido.transcrever, [], 7000)

        if noite.dormindo():
            volta_a_dormir = threading.Timer(config.NOITE_VOLTA_MIN * 60, recado, ("noite_volta", ""))
            volta_a_dormir.daemon = True
            volta_a_dormir.start()
        else:
            await entregar_guardados(cerebro, falar)
        ouvido.descartar_audio()
        print("[aguardando 'Jarvis']")


if __name__ == "__main__":
    if "--checar" in sys.argv:  # só confere se tudo carrega, inclusive habilidades
        import ferramentas

        esperadas = {p.stem for p in habilidades.PASTA.glob("*.py")}
        sys.exit(0 if esperadas <= {t.name for t in ferramentas.TODAS} else 1)
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        asyncio.run(modo_texto() if "--texto" in sys.argv else modo_voz())
    except KeyboardInterrupt:
        print("\nJarvis desligado.")
    finally:
        hud.fechar()
    if habilidades.reiniciar:
        sys.exit(42)  # o .bat liga de novo
