# LOOTVAULT

**Aktuelle Version: V1.1.20 – Versionsbezogene Updatepakete**

[LOOTVAULT_UPDATE_v1.1.20.zip herunterladen](https://github.com/xDScSimon/LootVault/releases/download/v1.1.20/LOOTVAULT_UPDATE_v1.1.20.zip) · [Release-Notizen](https://github.com/xDScSimon/LootVault/releases/tag/v1.1.20)

LOOTVAULT verwaltet Sammlungen und Inventar lokal, mit Weboberfläche, Desktop-Launcher und optionalem Docker-Betrieb. Der vollständige Update-Payload mit Quellcode und Windows-Startdateien liegt im Release-ZIP. Die Dateien `README.txt`, `CHANGELOG.txt` und `TESTBERICHT.txt` sind auch hier im Repository verfügbar.

## V1.1.20

- Der Updater erkennt versionierte Release-ZIPs, zum Beispiel `LOOTVAULT_UPDATE_v1.1.20.zip`, und ordnet sie dem gleichnamigen GitHub-Tag zu.
- Downloadfortschritt zeigt den tatsächlichen Asset-Dateinamen an.
- Ältere Releases mit `LOOTVAULT_UPDATE.zip` bleiben kompatibel.
- Für den einmaligen Umstieg müssen im Release v1.1.20 beide Assetnamen mit identischem ZIP-Inhalt liegen. Ab v1.1.21 reicht der versionierte Dateiname.

## V1.1.16

- Diagnose-Center für Server, Datenbank, Speicherplatz, Abhängigkeiten, Ollama und Sicherungsstatus.
- Externe tägliche und manuelle SQLite-Sicherungen inklusive Produktfotos.
- Diagnoseantworten enthalten keine Passwörter oder Token; Produktfotos werden nicht übertragen.
- Revisionsgestützter Katalogcache und begrenzter Thumbnailcache.
- OBS-Akzentfarbe und Anzeigedauer.

## Installation und Daten

Das ZIP in den LOOTVAULT-Programmordner entpacken und vorhandene Programmdateien ersetzen. Persönliche Dateien wie `lootvault.db`, `login.secret`, `update_channel.json`, `CONFIG_LOOTVAULT.bat`, `.env` sowie `backups/` nicht löschen. Für Updates wird eine Sicherung verlangt; externe Datenordner separat sichern.

## Prüfung und bekannte Grenzen

Die Tests und ihre Abdeckung stehen in [TESTBERICHT.txt](TESTBERICHT.txt). Für die neue Updater-Änderung in V1.1.20 ist noch kein Laufzeittest durchgeführt. Linux-API- und Syntaxprüfungen sowie die Installation mit dem vorherigen Updater sind bestanden. Windows-EXE/WebView2, reales NAS-/USB-Ziel, Ollama, DroidCam und OBS wurden nicht praktisch geprüft.

**xDScSimon × AXIOM** · Your Loot. Your Rules.
