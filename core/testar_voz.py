"""Toca a mesma frase em várias vozes e tons para você escolher a do Jarvis.

Anote o número da que gostar e me diga, ou coloque no .env:
    JARVIS_VOZ=...   JARVIS_VOZ_TOM=...   JARVIS_VOZ_RITMO=...
"""
import sys

from voz import Boca

FRASE = ("Bom dia, chefe. São sete e quarenta. Em Jundiaí fazem dezenove graus, "
         "com chance de chuva no fim da tarde. Seus sistemas estão em ordem.")

OPCOES = [
    ("pt-BR-AntonioNeural", "-8%", "-5%"),
    ("pt-BR-AntonioNeural", "-15%", "-10%"),
    ("pt-BR-DonatoNeural", "-8%", "-5%"),
    ("pt-BR-FabioNeural", "-8%", "-5%"),
    ("pt-BR-HumbertoNeural", "-8%", "-5%"),
    ("pt-BR-JulioNeural", "-8%", "-5%"),
    ("pt-BR-NicolauNeural", "-8%", "-5%"),
    ("pt-BR-ValerioNeural", "-8%", "-5%"),
]

if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    boca = Boca()
    for n, (voz, tom, ritmo) in enumerate(OPCOES, start=1):
        print(f"{n}. {voz}  tom {tom}  ritmo {ritmo}")
        boca.falar(FRASE, voz=voz, tom=tom, ritmo=ritmo)
        input("   Enter para a próxima...")
    print("Fim. Me diga o número da que mais gostou.")
