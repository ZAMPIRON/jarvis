# Jarvis, Fase 1

Nesta versão você conversa com o Jarvis por texto no notebook. Ele usa o Claude da sua assinatura Pro, responde na hora a hora e data sem gastar limite, consulta o clima de Jundiaí, mostra o status do notebook e do PC e abre apps no PC pela rede Tailscale. A voz entra na Fase 2.

Use a mesma pasta nas duas máquinas: `C:\jarvis`.

## 1. No notebook (lenovo-paula)

1. Extraia o `jarvis-fase1.zip` em `C:\jarvis`.
2. Abra o PowerShell e rode, uma linha de cada vez:

   ```
   cd C:\jarvis
   py -3.14 -m venv .venv
   .venv\Scripts\pip install -r requirements-notebook.txt
   .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

   A última linha mostra um token secreto. Copie e guarde: ele vai nas duas máquinas.
3. Copie o arquivo `.env.exemplo` para `.env` (na mesma pasta), abra no Bloco de Notas e preencha:
   - `AGENTE_PC_TOKEN` = o token que você acabou de gerar
   - `AZURE_SPEECH_KEY` = a Key 1 do recurso Speech da Azure

## 2. No PC principal (gu)

1. Extraia o mesmo `jarvis-fase1.zip` em `C:\jarvis`.
2. No PowerShell:

   ```
   cd C:\jarvis
   py -3.14 -m venv .venv
   .venv\Scripts\pip install -r requirements-pc.txt
   ```

3. Crie o `.env` igual ao do notebook (o **mesmo** token). Pode copiar o arquivo do notebook.
4. Libere a porta do agente só para a rede Tailscale. Abra o PowerShell **como administrador** e rode:

   ```
   New-NetFirewallRule -DisplayName "Agente Jarvis" -Direction Inbound -Protocol TCP -LocalPort 8765 -RemoteAddress 100.64.0.0/10 -Action Allow
   ```

5. Dê dois cliques em `iniciar_agente_pc.bat`. Deve aparecer "Agente Jarvis ouvindo na porta 8765". Deixe a janela aberta.

## 3. Testar

No notebook, dê dois cliques em `iniciar_jarvis.bat` e experimente:

- `que horas são?` (responde na hora, marcado como [local])
- `como está o tempo hoje?`
- `como está o PC?`
- `quais apps você pode abrir no PC?`
- `abre o spotify no PC`

`nova conversa` limpa o contexto e `sair` encerra.

## Se algo der errado

- **"O agente do PC não respondeu"**: confira se o `iniciar_agente_pc.bat` está aberto no PC e se os dois aparecem como conectados no Tailscale. Se o nome `gu` não for encontrado, troque no `.env` do notebook por o IP do PC no Tailscale, por exemplo `AGENTE_PC_URL=http://100.x.y.z:8765`.
- **Erro de login do Claude**: rode `claude` no PowerShell do notebook e confirme que está logado na conta Pro.
- **Apps**: para liberar outro app, adicione uma linha em `agente_pc\apps.json` no PC (nome em minúsculas e o comando do Windows).

Me mande o print de qualquer erro que aparecer.
