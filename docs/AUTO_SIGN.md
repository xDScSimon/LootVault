# Automatische Release-Signatur für LootVault

Die automatische Signatur läuft auf dem Windows-PC mit dem vorhandenen LootVault-Release-Schlüssel. GitHub Actions erstellt zuerst das getestete Paket und einen Release-Entwurf. Das lokale Python-Skript prüft die Prüfsumme des Artefakts, gleicht Version und öffentlichen Schlüssel ab, signiert die ZIP über den lokalen SSH-Agenten und prüft die Signatur erneut. Die öffentliche Freigabedatei wird nur auf den exakt geprüften Stand von `main` geschrieben. GitHub Actions verifiziert sie beim nächsten Build erneut und veröffentlicht anschließend die ZIP samt Signatur.

## Einmalige Einrichtung

1. Im abgeschlossenen Workflow **LootVault CI and release** das Artefakt **release-auto-signer** herunterladen und entpacken.
2. Auf dem Windows-PC mit dem vorhandenen Schlüssel `AUTO_SIGN_EINRICHTEN.bat` starten. Python ab 3.10, Windows-OpenSSH und die GitHub CLI müssen verfügbar sein. Bei einer fehlenden oder abgelaufenen Anmeldung startet die Einrichtung die GitHub-Anmeldung im Browser. Gib den angezeigten Einmalcode auf der geöffneten GitHub-Seite ein und bestätige den Zugriff mit dem Konto, das Schreibzugriff auf LootVault hat. Das Setup nutzt die GitHub API. Git für Windows ist dafür nicht erforderlich. Anschließend läuft die Einrichtung im gleichen Fenster weiter.
3. `main` eintippen, wenn künftig erfolgreiche Builds dieses Branches automatisch signiert werden sollen. Die Vorschau und die Freigabe bilden damit denselben Vertrauenspfad über GitHub. Personen und Dienste mit Schreibzugriff auf `main` können beeinflussen, was signiert wird.
4. Falls der Schlüssel noch nicht im SSH-Agenten liegt, die Passphrase einmal lokal eingeben. Der Standardschlüssel liegt unter `%USERPROFILE%\.ssh\lootvault-release`. Bei einem anderen Schlüsselpfad fragt das Skript nach.

Wenn der Windows-SSH-Agent nicht erreichbar ist, fordert die Einrichtung einmal Administratorrechte an, um den Dienst automatisch zu starten. Danach wird der bestehende Schlüssel im normalen Benutzerkonto geladen. Alternativ kannst du den Dienst in einer **PowerShell als Administrator** aktivieren und anschließend die Einrichtung erneut starten.

```powershell
Set-Service ssh-agent -StartupType Automatic
Start-Service ssh-agent
```

Die Aufgabe **LootVault-ReleaseSigner** startet direkt sowie bei der Windows-Anmeldung. Sie prüft alle zwei Minuten auf einen erfolgreichen GitHub-Build der aktuellen Version. Der PC muss laufen und der Windows-Benutzer angemeldet sein. Der SSH-Agent muss den passenden Schlüssel weiterhin bereitstellen. Bereits veröffentlichte Releases werden übersprungen.

## Status und Fehlerdiagnose

- Das Protokoll liegt unter `%LOCALAPPDATA%\LootVault\ReleaseSigner\release-signer.log`.
- Wenn der Agent den Schlüssel verloren hat, die Einrichtung erneut öffnen und den Schlüssel laden. Zum sofortigen erneuten Prüfen in diesem Ordner `py -3 auto_sign_release.py --once` ausführen.
- Bei einer früheren Meldung über fehlendes Git nach erfolgreicher Browser-Anmeldung starte das Setup erneut. Es prüft, ob die CLI-Anmeldung schon aktiv ist.
- Bei einem Schreibfehler GitHub-CLI-Anmeldung und die Regeln für `main` prüfen. Bei einem Branch-Wechsel während der Signatur nimmt GitHub den Commit erst ab dem nächsten Prüflauf auf Basis des neuen Stands an.
- Zum Abschalten die Aufgabe **LootVault-ReleaseSigner** in der Windows-Aufgabenplanung beenden und löschen. Eine manuelle Freigabe ist weiterhin über `RELEASE_SIGNIEREN.bat` möglich.
