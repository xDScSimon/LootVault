# LOOTVAULT

**Aktuelle Version: V1.2.0 – überarbeitete Oberfläche und Inventarbereiche**

LOOTVAULT verwaltet Sammlungen lokal, mit Weboberfläche, Desktop-Launcher, OBS-Overlay und optionalem Docker-Betrieb.

## V1.2.0

- Vollständig überarbeitete Navigation und responsives Layout für Desktop und Mobilgeräte.
- Inventargegenstände lassen sich in **Behalten**, **Giveaway**, **Nicht mehr vorhanden** und **Wunschliste** einsortieren und filtern.
- Vorhandene Datensätze werden beim ersten Start automatisch aus Status und Bestand übernommen.
- RGB- und Designeinstellungen bleiben erhalten.
- Lokale KI, EAN-Onlineabfrage und Fernzugriff über ein privates Tailscale-Netz bleiben optional.

## Installation und Daten

Das Update-ZIP in den bestehenden LOOTVAULT-Programmordner entpacken und Programmdateien ersetzen. Persönliche Daten wie `lootvault.db`, `login.secret`, `update_channel.json`, `CONFIG_LOOTVAULT.bat`, `.env` sowie `backups/` nicht überschreiben oder löschen. Vor Updates ist eine Datensicherung erforderlich.

## Prüfung und bekannte Grenzen

Der aktuelle Testumfang und offene Plattformprüfungen stehen in [TESTBERICHT.txt](TESTBERICHT.txt). Windows-EXE/WebView2, reale Kamera- und OBS-Hardware, Fernzugriff im echten Tailnet sowie GitHub-Live-Update müssen auf Zielgeräten geprüft werden.

Das Workflow ".github/workflows/release.yml" baut Windows-Launcher und das versionierte Update-ZIP automatisch, sobald ein passender Tag (z. B. `v1.2.0`) gepusht wird. Tag und `VERSION.txt` müssen übereinstimmen. Der Workflow veröffentlicht das ZIP als GitHub-Release-Asset.

**xDScSimon × AXIOM** · Your Loot. Your Rules.
