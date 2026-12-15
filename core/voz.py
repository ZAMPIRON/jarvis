"""Ouvido (wake word + transcrição) e boca (voz) do Jarvis.

- Wake word: openWakeWord, modelo "hey_jarvis", rodando offline no notebook.
- Transcrição: Azure Speech em pt-BR, recebendo também os ~2,5 s ANTES da wake word,
  para que "Bom dia, Jarvis" e "E aí, Jarvis" cheguem inteiros.
- Voz: Azure Neural TTS (Antonio por padrão), com tom e ritmo de mordomo.
"""
from collections import deque
from xml.sax.saxutils import escape
import queue
import re
import threading
import time

import azure.cognitiveservices.speech as speechsdk
import numpy as np
import sounddevice as sd
from openwakeword.model import Model
from openwakeword.utils import download_models

import config

TAXA = 16000          # Hz, mono, 16 bits
QUADRO = 1280         # 80 ms por quadro (o que o openWakeWord espera)
PRE_ROLL = 30         # quadros guardados antes da wake word (~2,4 s)
MAX_FALA_S = 40       # tempo máximo de um pedido (ele fala com calma)


def _config_azure() -> speechsdk.SpeechConfig:
    if not config.AZURE_SPEECH_KEY:
        raise SystemExit("Falta AZURE_SPEECH_KEY no arquivo .env")
    cfg = speechsdk.SpeechConfig(subscription=config.AZURE_SPEECH_KEY,
                                 region=config.AZURE_SPEECH_REGION)
    cfg.speech_recognition_language = "pt-BR"
    return cfg


class Ouvido:
    def __init__(self) -> None:
        print("Carregando a wake word (na primeira vez baixa uns 5 MB)...")
        download_models(["hey_jarvis"])
        self._wake = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        self._fila: queue.Queue[np.ndarray] = queue.Queue()
        self._antes: deque[np.ndarray] = deque(maxlen=PRE_ROLL)
        self._interrompido = threading.Event()
        self._pico = 3000.0
        self._stream = self._abrir_microfone()

    def _abrir_microfone(self):
        stream = sd.InputStream(samplerate=TAXA, channels=1, dtype="int16",
                                blocksize=QUADRO, callback=self._chegou_audio)
        stream.start()
        return stream

    def _reabrir(self) -> None:
        """O microfone parou de mandar som (o notebook suspendeu ou o fone saiu): abre de novo."""
        print("[voz] o microfone parou; reabrindo...")
        try:
            self._stream.close()
        except Exception:
            pass
        try:
            sd._terminate()
            sd._initialize()  # relê a lista de microfones
            self._stream = self._abrir_microfone()
        except Exception as erro:
            print(f"[voz] ainda sem microfone: {erro}")

    def _chegou_audio(self, dados, quadros, tempo, status) -> None:
        self._fila.put(self._amplificar(dados[:, 0]))

    def _amplificar(self, quadro: np.ndarray) -> np.ndarray:
        """Ganho automático: voz baixa ou longe do microfone chega forte na wake word e na Azure.
        Acompanha o pico da voz com decaimento lento e mira ~45% da escala; o ganho fica entre
        1x e GANHO_MAX (para não transformar chiado em palavra)."""
        pico = float(np.abs(quadro).max()) or 1.0
        self._pico = max(pico, self._pico * 0.995)
        alvo = 0.45 * 32767
        ganho = min(config.GANHO_MAX, max(1.0, alvo / max(self._pico, 300.0)))
        return np.clip(quadro.astype(np.float32) * ganho, -32768, 32767).astype(np.int16)

    def descartar_audio(self) -> None:
        """Joga fora o que o microfone captou enquanto o Jarvis falava ou pensava."""
        while not self._fila.empty():
            self._fila.get_nowait()
        self._antes.clear()
        self._wake.reset()

    def interromper(self) -> None:
        """Faz esperar_wake_word voltar na hora (atalho Ctrl+Alt+J ou aviso do PC)."""
        self._interrompido.set()

    def esperar_wake_word(self) -> list[np.ndarray] | None:
        """Bloqueia até ouvir "Jarvis"; devolve o áudio dos segundos anteriores.
        Devolve None se alguém chamou interromper()."""
        sem_som = 0
        while True:
            if self._interrompido.is_set():
                self._interrompido.clear()
                return None
            try:
                quadro = self._fila.get(timeout=0.2)
            except queue.Empty:
                sem_som += 1
                if sem_som >= 25:  # 5 s sem nenhum som chegando: microfone morto
                    self._reabrir()
                    sem_som = 0
                continue
            sem_som = 0
            self._antes.append(quadro)
            nota = max(self._wake.predict(quadro).values())
            if nota >= config.LIMIAR_WAKE:
                self._wake.reset()
                return list(self._antes)

    def esperar_voz(self, segundos: float) -> list[np.ndarray] | None:
        """Escuta local, sem Azure: devolve o começo da fala assim que alguém falar, ou None.
        Assim o áudio só vai para a Azure quando há voz (poupa a cota grátis)."""
        antes: deque[np.ndarray] = deque(maxlen=12)
        piso, altos = None, 0
        limite = time.monotonic() + segundos
        while time.monotonic() < limite:
            try:
                quadro = self._fila.get(timeout=0.2)
            except queue.Empty:
                continue
            antes.append(quadro)
            volume = float(np.sqrt(np.mean(quadro.astype(np.float32) ** 2)))
            piso = volume if piso is None else min(piso, volume)
            altos = altos + 1 if volume > max(900.0, piso * 3) else 0
            if altos >= 3:
                return list(antes)
        return None

    def transcrever(self, antes: list[np.ndarray], silencio_inicial_ms: int) -> str:
        """Transcreve um pedido. Devolve "" se ninguém falou."""
        cfg = _config_azure()
        cfg.set_property(speechsdk.PropertyId.SpeechServiceConnection_InitialSilenceTimeoutMs,
                         str(silencio_inicial_ms))
        cfg.set_property(speechsdk.PropertyId.Speech_SegmentationSilenceTimeoutMs, str(config.PAUSA_FALA_MS))
        entrada = speechsdk.audio.PushAudioInputStream()
        reconhecedor = speechsdk.SpeechRecognizer(
            speech_config=cfg, audio_config=speechsdk.audio.AudioConfig(stream=entrada))

        resultado: list = []
        tarefa = threading.Thread(target=lambda: resultado.append(reconhecedor.recognize_once()))
        for quadro in antes:
            entrada.write(quadro.tobytes())
        tarefa.start()
        limite = time.monotonic() + MAX_FALA_S
        while tarefa.is_alive() and time.monotonic() < limite:
            try:
                entrada.write(self._fila.get(timeout=0.1).tobytes())
            except queue.Empty:
                pass
        entrada.close()
        tarefa.join(timeout=5)

        if not resultado:
            return ""
        r = resultado[0]
        if r.reason == speechsdk.ResultReason.RecognizedSpeech:
            return r.text.strip()
        if r.reason == speechsdk.ResultReason.Canceled:
            detalhe = r.cancellation_details
            print(f"[azure] transcrição cancelada: {detalhe.reason} {detalhe.error_details}")
        return ""


def _pronuncia(ssml_texto: str) -> str:
    """Fala "Járvis" (tônica no JÁ), como o Gustavo pronuncia, sem mudar o texto mostrado."""
    return re.sub(r"\bjarvis\b", '<sub alias="Járvis">Jarvis</sub>', ssml_texto, flags=re.IGNORECASE)


class Boca:
    def __init__(self) -> None:
        cfg = _config_azure()
        saida = speechsdk.audio.AudioOutputConfig(use_default_speaker=True)
        self._sintetizador = speechsdk.SpeechSynthesizer(speech_config=cfg, audio_config=saida)

    def falar(self, texto: str, voz: str | None = None, tom: str | None = None,
              ritmo: str | None = None, volume: str | None = None) -> None:
        voz = voz or config.VOZ
        vol = f' volume="{escape(volume)}"' if volume else ""  # modo noite: mais baixo
        ssml = (
            '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="pt-BR">'
            f'<voice name="{voz}"><prosody pitch="{tom or config.VOZ_TOM}" '
            f'rate="{ritmo or config.VOZ_RITMO}"{vol}>{_pronuncia(escape(texto))}</prosody></voice></speak>'
        )
        r = self._sintetizador.speak_ssml_async(ssml).get()
        if r.reason == speechsdk.ResultReason.Canceled:
            detalhe = r.cancellation_details
            print(f"[azure] voz falhou: {detalhe.reason} {detalhe.error_details}")


def bip(suave: bool = False) -> None:
    if suave:  # modo noite: um "tic" baixinho no lugar do bip
        try:
            t = np.arange(int(0.09 * 44100)) / 44100
            onda = np.sin(2 * np.pi * 660 * t) * np.hanning(len(t)) * 0.06
            sd.play(onda.astype(np.float32), 44100)
            sd.wait()
        except Exception:
            pass
        return
    try:
        import winsound
        winsound.Beep(880, 110)
    except (ImportError, RuntimeError):
        pass
