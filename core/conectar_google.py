"""Conecta a conta Google ao Jarvis (uma vez). Depois testa agenda e e-mails."""
import sys

import google_conta

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

print("Vou abrir o navegador. Entre com seu Gmail principal e marque TODAS as permissões")
print("(ler e-mails, ver agenda e enviar e-mails; enviar só acontece depois do seu 'confirma').")
print('Se aparecer "O Google não verificou este app", clique em Avançado e depois em "Acessar Jarvis".\n')
try:
    google_conta.conectar()
except google_conta.SemConexao as erro:
    print(f"Erro: {erro}")
    sys.exit(1)

print("Conta conectada! Testando...\n")
print(google_conta.agenda())
print()
emails = google_conta.emails_nao_lidos(maximo=3)
# No teste mostramos só a primeira linha (a contagem), para não expor e-mails na tela.
print(emails.splitlines()[0])
print("\nTudo certo. Pode fechar esta janela.")
