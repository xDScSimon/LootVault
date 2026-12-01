# LootVault

Lokale Inventarverwaltung mit EAN-Suche, Fotos, Giveaway-Pool und OBS-Overlay. Die Installation und den Wechsel von einer bestehenden Vault beschreibt die [Anleitung](README.txt).

## Inventar ab 1.6.0

LootVault öffnet das Inventar mit Bestandskennzahlen, Bereichsfiltern und Liste oder Galerie. Die Hauptnavigation führt zu Auswertung, OBS-Studio und Einstellungen. Live-Sync lässt sich direkt im Arbeitsbereich ein- und ausschalten.

Die Datenschutzhinweise sind vor und nach der Anmeldung unter `/datenschutz` erreichbar. Die [Anleitung für Betreiber](docs/DATENSCHUTZ.md) beschreibt, welche Angaben du bei einer gemeinsam genutzten Vault ergänzen kannst.

[Desktop-Ansicht](docs/vorschau/inventar-desktop.webp) · [Smartphone-Ansicht](docs/vorschau/inventar-mobil.webp)

## Release für die 1.x-Reihe

GitHub Actions testet Änderungen unter Windows und Linux und baut beide Windows-Launcher aus dem Go-Quelltext. Für eine neue Version bereitet der Workflow auf main einen GitHub-Release als Entwurf vor. Der bisherige öffentliche Release bleibt bis zur geprüften Freigabe aktuell.

1. Im erfolgreichen Workflow **LootVault CI and release** das Artefakt **windows-package** herunterladen und entpacken. Die SHA-256 der inneren ZIP steht in der Zusammenfassung des Builds.
2. Auf dem eigenen Windows-PC im entpackten Artefakt **RELEASE_SIGNIEREN.bat** ausführen und die SHA-256 des Builds eingeben. Die mitgelieferte ZIP wird automatisch ausgewählt. Beim ersten Mal erzeugt OpenSSH einen Ed25519-Schlüssel in deinem Benutzerordner. Eine Passphrase festlegen und den privaten Schlüssel separat sichern.
3. Aus dem erzeugten Ordner **release-freigabe** nur **release-trust.pub** ins Projektstammverzeichnis und **vVERSION.sig** nach **release-approvals/** übernehmen. Beide öffentlichen Dateien gemeinsam auf main einchecken. Der private Schlüssel verbleibt auf dem Signierrechner.
4. Der Workflow baut erneut, verifiziert die Freigabe gegen die tatsächlich erzeugte ZIP und veröffentlicht ZIP und Signatur gemeinsam. Bei geänderten Paketbytes ist eine neue Freigabe erforderlich. Den öffentlichen Schlüssel für die Erstinstallation zusätzlich über einen unabhängigen Kanal bestätigen.

Die Versionsquelle ist VERSION.txt. Nach Änderungen an der [Anleitungsvorlage](docs/README.template.txt) oder dem Changelog die README mit `python tools/build_release.py --write-readme` aktualisieren. Die Prüfungen stehen in [TESTBERICHT.txt](TESTBERICHT.txt).
