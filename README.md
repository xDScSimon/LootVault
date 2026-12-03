# LootVault

Lokale Inventarverwaltung mit EAN-Suche, Fotos, Giveaway-Pool und OBS-Overlay. Die Installation und den Wechsel von einer bestehenden Vault beschreibt die [Anleitung](README.txt).

## v1.9.35 – Unboxing, Box-Rückblick und Giveaway-Verlauf (Entwicklungsbuild)

Beim Auspacken bleiben der Box-Monat und offene Barcodes griffbereit. Ein Fund erscheint im OBS-Overlay erst nach manueller Freigabe. Der Box-Rückblick trennt bestätigte Werte, Schätzungen und Preise ohne Einordnung. Giveaways lassen sich reservieren und als verschickt markieren.

## v1.9.34 – Vorabdownload stoppen (Entwicklungsbuild)

Beim Speichern deaktivierter Online-Updates stoppt ein laufender Vorabdownload und unvollständige Dateien werden gelöscht. Die Installation bleibt an deine Bestätigung gebunden.

## v1.9.33 – Cyber-Fotokarten (Entwicklungsbuild)

3D-Neigung, Glanz und Scan-Linie sind auf den Bildbereich begrenzt. Keine überlagernde Vorschau; Klick öffnet die Artikelakte. Updates werden nach der Prüfung automatisch heruntergeladen; ein Menüpunkt zeigt verfügbare Updates an. Installation nur nach Bestätigung.

## v1.9.32 – RGB & integrierter Updater (Entwicklungsbuild)

Die RGB-Einstellung umfasst die Dashboard- und Inventarboxen sowie den aktiven Menüstreifen. Online-Updates zeigen den Download im Hauptfenster, installieren nach dessen Schließen im Hintergrund und starten automatisch neu. Beim Wechsel von v1.9.31 erscheint noch einmal das alte Updatefenster.

## v1.9.31 – Direktbearbeitung (Entwicklungsbuild)

In Liste, Galerie und Artikelakte öffnet Bearbeiten einen Dialog. Speichern & schließen kehrt zum bisherigen Inventarfilter zurück; bei Fehlern bleibt der Entwurf erhalten. Die Uiverse-Bildvorschau vergrößert Produktfotos beim Hover, ohne die Bedienung auf Touchgeräten zu verändern.

## v1.9.30 – Command Center (Entwicklungsbuild)

Eigene Startseite mit tatsächlichen Inventardaten, Box-Monaten, Bereichsverteilung, neuen Artikeln und Schnellzugriff. Die Desktop-Seitenleiste bündelt Inventar, Erfassung, Giveaways, Wunschliste, Auswertung, OBS und Updates. Auf kleinen Displays passt sich die Navigation an. Themes und RGB bleiben erhalten. Die 1.9.x-Reihe ist die Entwicklungslinie; der erste offizielle Release wird separat freigegeben.

## Integriertes Update Center

Das Update Center ist direkt in der Hauptnavigation integriert. Die Windows-App prüft standardmäßig beim Start im Hintergrund auf neuere Releases. Bei einem Treffer zeigt sie den Versionsvergleich, Release-Notizen und „Update installieren & neu starten“. Installation erst nach Bestätigung, mit Signaturprüfung, Pflicht-Backup und anschließendem Neustart. Startprüfung und Online-Updates sind getrennt einstellbar. Offline bleibt LootVault nutzbar; der unabhängige Reparatur-Updater bleibt erhalten.

## Inventar und Geräteverbindung ab 1.8.0

Spectrum setzt die Suche, Bereichsfilter und Artikel in den Mittelpunkt. Rechts stehen Sammlungswert, Bestand, Giveaway-Menge und Live-Sync. Der Katalog zeigt 24 Ergebnisse pro Seite. Die Suche durchsucht alle Artikel. Der CSV-Export erfasst den gesamten Bestand.

Unter **Einstellungen → Datenschutz & Verbindungen** findest du Privatmodus, EAN-Freigabe, aktuelle Verbindungsdaten sowie Links zur Datenschutzerklärung und zum OBS-Setup. Die [Anleitung für Betreiber](docs/DATENSCHUTZ.md) erklärt, wie du eigene Angaben für eine gemeinsam genutzte Vault ergänzt.

In der Windows-App öffnet **OBS-Studio → Streaming-PC verbinden** den Heimnetz-Assistenten und die Browserquellen. Unter **Geräte verbinden & Datenschutz** lässt sich dieselbe Verbindung mit einem QR-Code für das Handy nutzen. Beim ersten Einschalten bestätigt der Nutzer die gezielte Firewallregel. Die Live-Kamera im Handy-Browser benötigt HTTPS. Das Scan-Overlay bleibt bis zum nächsten Barcode-Scan leer und zeigt ausschließlich diesen Artikel mit EAN, Titel, Franchise, Kategorie, ggf. Einzelwert und Produktfoto. Datenänderungen und ausgewählte Recherche-Treffer werden ohne zusätzlichen Klick synchronisiert; private Notizen bleiben in der Vault. Es gibt keine Inventarliste und keinen Box-Gesamtwert im Stream. Vorhandene Browserquellen-Links bleiben gültig; einmal in OBS aktualisieren. Info & Credits zeigt das Creator-Team mit eigenem AXIOM-Neon-Cyber-Porträt, acht Kanal-Icons, die GitHub-Seite und Lizenzhinweise.

[Desktop-Ansicht](docs/vorschau/inventar-desktop.webp) · [Smartphone-Ansicht](docs/vorschau/inventar-mobil.webp) · [Datenschutz](docs/vorschau/datenschutz.webp) · [Credits](docs/vorschau/credits.webp)

## Release für die 1.x-Reihe

GitHub Actions testet Änderungen unter Windows und Linux und baut beide Windows-Launcher aus dem Go-Quelltext. Für eine neue Version bereitet der Workflow auf main einen GitHub-Release als Entwurf vor. Der bisherige öffentliche Release bleibt bis zur geprüften Freigabe aktuell.

### Automatisch signieren und veröffentlichen

Auf dem Windows-PC mit dem vorhandenen Release-Schlüssel einmal das Artefakt **release-auto-signer** aus GitHub Actions entpacken und `AUTO_SIGN_EINRICHTEN.bat` starten. Danach signiert eine lokale Aufgabe erfolgreiche Release-Builds von `main` über den SSH-Agenten. Sie schickt die geprüfte `.sig` an GitHub. Der Release-Workflow übernimmt die Veröffentlichung. [Einrichtung und Fehlerdiagnose](docs/AUTO_SIGN.md)

### Manuelle Freigabe

1. Im erfolgreichen Workflow **LootVault CI and release** das Artefakt **windows-package** herunterladen und entpacken. Die SHA-256 der inneren ZIP steht in der Zusammenfassung des Builds.
2. Auf dem eigenen Windows-PC im entpackten Artefakt **RELEASE_SIGNIEREN.bat** ausführen und die SHA-256 des Builds eingeben. Die mitgelieferte ZIP wird automatisch ausgewählt. Beim ersten Mal erzeugt OpenSSH einen Ed25519-Schlüssel in deinem Benutzerordner. Eine Passphrase festlegen und den privaten Schlüssel separat sichern.
3. Aus dem erzeugten Ordner **release-freigabe** nur **release-trust.pub** ins Projektstammverzeichnis und **vVERSION.sig** nach **release-approvals/** übernehmen. Beide öffentlichen Dateien gemeinsam auf main einchecken. Der private Schlüssel verbleibt auf dem Signierrechner.
4. Der Workflow baut erneut, verifiziert die Freigabe gegen die tatsächlich erzeugte ZIP und veröffentlicht ZIP und Signatur gemeinsam. Bei geänderten Paketbytes ist eine neue Freigabe erforderlich. Den öffentlichen Schlüssel für die Erstinstallation zusätzlich über einen unabhängigen Kanal bestätigen.

### Signatur aus einem Python-Skript übernehmen

Das Signierpaket enthält `tools/approve_release.py`. Mit `--signature-stdout` liefert der Prozess die geprüfte öffentliche Signatur direkt auf der Standardausgabe. Hinweise und Rückfragen erscheinen auf stderr. Die üblichen Freigabedateien entstehen zusätzlich im Ausgabeordner.

```powershell
py -3 tools/approve_release.py --sha256 <SHA-256-aus-dem-Build> --signature-stdout
```

Ersetze in der Befehlszeile den Platzhalter durch die 64-stellige Prüfsumme. Wenn mehrere ZIPs im Ordner liegen, gib den Pfad zur gewünschten ZIP als erstes Argument an. Bei einem Aufruf aus Python liefert `subprocess.run(..., check=True, stdout=subprocess.PIPE).stdout` die Signaturbytes. OpenSSH verwendet dabei den lokalen Schlüssel und fragt bei Bedarf nach seiner Passphrase.

Die Versionsquelle ist VERSION.txt. Nach Änderungen an der [Anleitungsvorlage](docs/README.template.txt) oder dem Changelog die README mit `python tools/build_release.py --write-readme` aktualisieren. Die Prüfungen stehen in [TESTBERICHT.txt](TESTBERICHT.txt).

### UI Polish
Konto-Anzeigename, themeabhängige Scrollbars, Uiverse-Tooltips und Neon-Eingaben; Dialoge schließen per Außenklick.

Mehrfachauswahl über Neon-Checkboxen, gemeinsame Bereichszuordnung und neuer Live-Sync-Spektrum-Schalter.
