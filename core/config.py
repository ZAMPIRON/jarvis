"""Configuração do Jarvis Core, lida do arquivo .env na pasta do projeto."""
from pathlib import Path
import os

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

# Agente do PC principal (pela rede Tailscale)
AGENTE_PC_URL = os.getenv("AGENTE_PC_URL", "http://gu:8765").rstrip("/")
AGENTE_PC_TOKEN = os.getenv("AGENTE_PC_TOKEN", "")
# Porta onde o notebook recebe recados do PC (atalho Ctrl+Alt+J e tarefas prontas)
PORTA_NOTEBOOK = int(os.getenv("JARVIS_PORTA_NOTEBOOK", "8766"))
# HUD (Fase 6): página em tela cheia, só dentro do notebook. JARVIS_HUD=0 não abre a tela sozinho.
PORTA_HUD = int(os.getenv("JARVIS_PORTA_HUD", "8767"))
ABRIR_HUD = os.getenv("JARVIS_HUD", "1") != "0"

# Modelos do Claude (aliases do Claude Code; usam a sua assinatura Pro)
MODELO_PADRAO = os.getenv("JARVIS_MODELO", "sonnet")

# Localização para o clima (Jundiaí-SP)
CIDADE = os.getenv("JARVIS_CIDADE", "Jundiaí")
LATITUDE = float(os.getenv("JARVIS_LAT", "-23.186"))
LONGITUDE = float(os.getenv("JARVIS_LON", "-46.884"))

# Azure Speech (usado a partir da Fase 2)
AZURE_SPEECH_KEY = os.getenv("AZURE_SPEECH_KEY", "")
AZURE_SPEECH_REGION = os.getenv("AZURE_SPEECH_REGION", "brazilsouth")

NOME_USUARIO = os.getenv("JARVIS_TRATAMENTO", "chefe")

# Voz (Fase 2)
VOZ = os.getenv("JARVIS_VOZ", "pt-BR-AntonioNeural")
VOZ_TOM = os.getenv("JARVIS_VOZ_TOM", "-8%")        # mais grave
VOZ_RITMO = os.getenv("JARVIS_VOZ_RITMO", "-5%")    # um pouco mais pausado
# Spotify (Fase 4): Client ID do app em developer.spotify.com; dispositivo preferido quando nada toca
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "")
SPOTIFY_DISPOSITIVO = os.getenv("SPOTIFY_DISPOSITIVO", "GU")

LIMIAR_WAKE = float(os.getenv("JARVIS_LIMIAR_WAKE", "0.35"))  # 0 a 1; menor = acorda mais fácil
GANHO_MAX = float(os.getenv("JARVIS_GANHO_MAX", "6"))  # quanto o microfone pode ser amplificado
# Quanto silêncio (ms) encerra o pedido. Ele faz pausas para pensar: 800 cortava a frase no meio.
PAUSA_FALA_MS = int(os.getenv("JARVIS_PAUSA_FALA_MS", "2500"))

# Lembrete de água (core/agua.py). Mude no .env; minutos e horários HH:MM.
AGUA_LIGADA = os.getenv("JARVIS_AGUA", "1") != "0"
AGUA_INTERVALO = int(os.getenv("JARVIS_AGUA_INTERVALO", "60"))
AGUA_INSISTIR = int(os.getenv("JARVIS_AGUA_INSISTIR", "2"))
AGUA_ADIAR = int(os.getenv("JARVIS_AGUA_ADIAR", "5"))
AGUA_INICIO = os.getenv("JARVIS_AGUA_INICIO", "08:00")
AGUA_FIM = os.getenv("JARVIS_AGUA_FIM", "22:00")
AGUA_TOM = os.getenv("JARVIS_AGUA_TOM", "mordomo")  # mordomo ou gentil
AGUA_META = int(os.getenv("JARVIS_AGUA_META", "8"))  # copos por dia (também muda por voz)
AGUA_ATIVO = int(os.getenv("JARVIS_AGUA_ATIVO", "10"))  # minutos sem mouse/teclado = ausente

# Ajudante do Gustavo (prazos, só leitura). A senha fica só no .env.
AJUDANTE_URL = os.getenv("JARVIS_AJUDANTE_URL", "https://zampiron.github.io/ajudante-do-gustavo/").rstrip("/") + "/"
AJUDANTE_USUARIO = os.getenv("JARVIS_AJUDANTE_USUARIO", "gustavo")
AJUDANTE_SENHA = os.getenv("JARVIS_AJUDANTE_SENHA", "")
# Alerta do limite do Claude Pro (porcentagem)
LIMITE_ALERTA = int(os.getenv("JARVIS_LIMITE_ALERTA", "80"))
# Modo noite: volume da voz (Azure: x-soft, soft, medium...) e minutos até voltar a apagar
NOITE_VOLUME = os.getenv("JARVIS_NOITE_VOLUME", "soft")
NOITE_VOLTA_MIN = float(os.getenv("JARVIS_NOITE_VOLTA_MIN", "3"))
