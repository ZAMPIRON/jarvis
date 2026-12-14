"""Avisos (notificações do Windows) na tela do PC, sem biblioteca extra.

O texto vai por variável de ambiente e entra como nó de texto no XML: nada dele vira código.
"""
import os
import subprocess

_SCRIPT = r"""
$t = $env:JARVIS_AVISO_TITULO; $m = $env:JARVIS_AVISO_TEXTO
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$n = $x.GetElementsByTagName('text')
$n.Item(0).AppendChild($x.CreateTextNode($t)) > $null
$n.Item(1).AppendChild($x.CreateTextNode($m)) > $null
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))
"""


def avisar(texto: str, titulo: str = "Jarvis") -> None:
    """Mostra uma notificação no canto da tela. Não espera o PowerShell terminar."""
    env = {**os.environ, "JARVIS_AVISO_TITULO": titulo[:100], "JARVIS_AVISO_TEXTO": texto[:500]}
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", _SCRIPT],
                     env=env, creationflags=subprocess.CREATE_NO_WINDOW)
