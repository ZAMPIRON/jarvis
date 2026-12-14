"""Conecta a conta do Spotify ao Jarvis (uma vez)."""
import sys

import musica

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

print("Vou abrir o navegador. Entre na sua conta do Spotify e clique em Concordar.\n")
try:
    nome = musica.conectar()
except musica.SemConexao as erro:
    print(f"Erro: {erro}")
    sys.exit(1)
print(f"Spotify conectado: conta de {nome}.\n")
print(musica.listar_dispositivos())
print("\nTudo certo. Pode fechar esta janela.")
