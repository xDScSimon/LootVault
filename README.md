# LOOTVAULT

**Aktuelle Version: V1.1.16 – Diagnostics & Backup**

[LOOTVAULT_UPDATE.zip herunterladen](https://github.com/xDScSimon/LootVault/releases/download/v1.1.16/LOOTVAULT_UPDATE.zip) · [Release-Notizen](https://github.com/xDScSimon/LootVault/releases/tag/v1.1.16)

LOOTVAULT verwaltet Sammlungen und Inventar lokal, mit Weboberfläche, Desktop-Launcher und optionalem Docker-Betrieb. Der vollständige Update-Payload mit Quellcode und Windows-Startdateien liegt im Release-ZIP. Die Dateien `README.txt`, `CHANGELOG.txt` und `TESTBERICHT.txt` sind auch hier im Repository verfügbar.

## V1.1.16

- Diagnose-Center für Server, Datenbank, Speicherplatz, Abhängigkeiten, Ollama und Sicherungsstatus.
- Externe tägliche und manuelle SQLite-Sicherungen inklusive Produktfotos.
- Diagnoseantworten enthalten keine Passwörter oder Token; Produktfotos werden nicht übertragen.
- Revisionsgestützter Katalogcache und begrenzter Thumbnailcache.
- OBS-Akzentfarbe und Anzeigedauer.

## Installation und Daten

Das ZIP in den LOOTVAULT-Programmordner entpacken und vorhandene Programmdateien ersetzen. Persönliche Dateien wie `lootvault.db`, `login.secret`, `update_channel.json`, `CONFIG_LOOTVAULT.bat`, `.env` sowie `backups/` nicht löschen. Für Updates wird eine Sicherung verlangt; externe Datenordner separat sichern.

## Prüfung und bekannte Grenzen

Die Tests und ihre Abdeckung stehen in [TESTBERICHT.txt](TESTBERICHT.txt). Linux-API- und Syntaxprüfungen sowie die Installation mit dem vorherigen Updater sind bestanden. Windows-EXE/WebView2, reales NAS-/USB-Ziel, Ollama, DroidCam und OBS wurden nicht praktisch geprüft.

**xDScSimon × AXIOM** · Your Loot. Your Rules.
