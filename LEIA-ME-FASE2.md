# Jarvis, Fase 2: voz

Agora o Jarvis acorda quando você chama, entende o que você fala e responde em voz alta. Só o notebook muda: o agente do PC continua igual.

## Instalar (no notebook)

1. Feche o Jarvis se estiver aberto.
2. Extraia o `jarvis-fase2.zip` em `C:\jarvis`, por cima dos arquivos antigos. Seu `.env` não é apagado.
3. No terminal, dentro de `C:\jarvis`:

   ```
   .venv\Scripts\pip install -r requirements-notebook.txt
   ```

4. Abra o seu `.env` e cole no final as linhas de voz que estão no final do `.env.exemplo` (de `# Voz (Fase 2)` para baixo).
5. Se aparecer erro sobre "Microsoft.CognitiveServices.Speech" ou DLL, instale o [Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) e tente de novo.
6. Confira o microfone: em Configurações do Windows > Privacidade > Microfone, deixe ligado "Permitir que aplicativos da área de trabalho acessem o microfone".

## Escolher a voz

Dê dois cliques em `testar_voz.bat`. Ele lê a mesma frase em 8 versões. Me diga o número da que mais gostar, ou troque `JARVIS_VOZ`, `JARVIS_VOZ_TOM` e `JARVIS_VOZ_RITMO` no `.env`.

## Usar

Dê dois cliques em `iniciar_jarvis.bat`. Ele diz "Jarvis online, chefe." e fica esperando.

- **"E aí, Jarvis"**: toca um bip e ele responde "Pois não, chefe?". Aí é só pedir.
- **"E aí, Jarvis, que horas são?"**: dá para falar tudo de uma vez, sem esperar o bip.
- **"Bom dia, Jarvis"**: faz o briefing com o dia, o clima e o estado do notebook e do PC.
- Depois de cada resposta ele escuta por mais 7 segundos sem precisar dizer "Jarvis" de novo.
- **"Nova conversa"** limpa o contexto. **"Pode dormir"** desliga o Jarvis.

O modo texto da Fase 1 continua no `iniciar_jarvis_texto.bat`.

## Ajustes

- **Não acorda quando você chama:** no `.env`, baixe `JARVIS_LIMIAR_WAKE` para `0.35`. Esta versão usa um detector pronto, treinado para "hey Jarvis". "E aí, Jarvis" soa parecido e costuma funcionar melhor que "Bom dia, Jarvis". Mais para frente vamos treinar um detector com a sua voz.
- **Acorda sozinho:** suba `JARVIS_LIMIAR_WAKE` para `0.6`.
- **Erro 401 ou "Canceled" da Azure:** confira `AZURE_SPEECH_KEY` e se `AZURE_SPEECH_REGION` é a região do recurso (`brazilsouth`).
- **Ouve o próprio eco:** use fone de ouvido ou abaixe o volume. Um microfone com cancelamento de eco resolve de vez.

Me mande o que aparecer no terminal se algo não funcionar.
