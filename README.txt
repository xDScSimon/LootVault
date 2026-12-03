LOOTVAULT 1.9.35 • Installation und Betrieb

Lootchest auspacken, bewerten und weitergeben
Unter Artikel erfassen kannst du den Unboxing-Modus einschalten. Wähle den
Box-Monat einmal und scanne die Artikel nacheinander. Unbekannte Barcodes
kannst du später aus der Warteschlange auf demselben Gerät und Browser
ergänzen. Im Unboxing-Modus wird ein Fund nicht automatisch in OBS gezeigt:
Nutze dafür „Jetzt in OBS zeigen“, wenn deine OBS-Übertragung aktiv ist.
Beim normalen Scannen bleibt das bisherige Verhalten erhalten.

Im Box-Rückblick wählst du einen Monat und siehst Inhalt, Inventarbereiche
und fehlende Stückwerte. Bestätigte Werte, Schätzungen und ältere Preise
ohne Einordnung werden getrennt angezeigt. Online-Preisvorschläge werden als
Schätzungen gekennzeichnet. Die Einordnung lässt sich am Artikel ändern.

Unter Giveaways kannst du Artikel reservieren und als verschickt markieren.
Der private Verlauf hält fest, aus welcher Box der Artikel ursprünglich kam.
Es werden keine Versandadressen gesammelt oder im Stream angezeigt.

Integriertes Update Center (Windows-Desktop)
Beim Programmstart prüft LootVault standardmäßig im Hintergrund, ob ein neuer
regulärer, signierter Release auf GitHub verfügbar ist. Nach dem Anmelden erscheint
bei einem Treffer ein Hinweis mit „Update ansehen“ und „Später“ sowie ein Punkt
am Update Center. Das Update wird automatisch heruntergeladen und signaturgeprüft;
der Vorabdownload bleibt bis zur Installation oder zum Beenden der App bereit. Der Hinweis kann
ausgeblendet werden; im Fußbereich bleibt der Update-Link verfügbar.
In der Hauptnavigation unter Update Center stehen installierte und
verfügbare Version, letzte Prüfung, Downloadgröße und Release-Notizen. Dort
lassen sich Startprüfung und Online-Updates separat einstellen. Einmal manuell
nach Updates suchen funktioniert auch ohne aktivierte Startprüfung.
Wenn du Online-Updates deaktivierst und speicherst, stoppt ein laufender
Vorabdownload und LootVault entfernt die temporären Dateien.
„Update installieren & neu starten“ benötigt deine Bestätigung. Vorher alle
Entwürfe auf PC und Handy speichern. LootVault lädt das signierte Paket herunter,
prüft SHA-256, Ed25519-Signatur, Version und Dateiliste im Hauptfenster.
Danach beendet sich LootVault; ein Hintergrundprozess erstellt die Pflicht-Sicherung
und installiert mit Rollback bei Fehlern. Nach Erfolg startet LootVault automatisch
neu, ohne separates Installationsfenster. Fehler werden angezeigt und protokolliert.
Beim Wechsel von v1.9.31 oder älter erscheint noch einmal der bisherige Updater.
Keine ungefragte Installation. Der unabhängige Reparatur-Updater bleibt erhalten.
Bei fehlender Internetverbindung bleibt die Vault nutzbar.

Erstinstallation und Wechsel von 1.3.x
Windows x64 benötigt Python 3.10–3.13 mit Tk, Microsoft Edge WebView2 und
den OpenSSH-Client. Der erste Start installiert die Python-Pakete über das Internet.
Lade die veröffentlichte LOOTVAULT_SIGNED_v1.9.35.zip und ihre .zip.sig
in denselben Ordner. Bestätige den öffentlichen Ed25519-Schlüssel des Herausgebers
über einen unabhängigen Kanal. Verwende aus einer vertrauenswürdigen Kopie des
Quellstands das Prüfwerkzeug. Beispiel im Ordner des Quellstands:
  py -3 tools\first_install.py LOOTVAULT_SIGNED_v1.9.35.zip herausgeber.pub C:\LootVault-Neu
Das Ziel muss neu sein. Die Prüfung kontrolliert die Signatur vor dem Entpacken.

Beim Umstieg zuerst alle Entwürfe speichern, den alten Server samt Tray beenden
und eine vollständige Kopie des bisherigen Programm- und Datenordners anlegen.
Kopiere aus dem gestoppten Datenordner lootvault.db samt vorhandenen -wal/-shm,
login.secret bzw. vault-auth.db, creator_state.json, scanner_source.json,
desktop_network.json und
backups in einen separaten Datenordner. Übernimm deine CONFIG_LOOTVAULT.bat und
update_channel.json in den neuen Programmordner und setze dort beispielsweise
  set "LOOTVAULT_DATA=D:\LootVault-Daten"
Kontrolliere bei externen Datenpfaden, dass die neue Installation auf die Kopie
zeigt. Hebe die Sicherung für eine Rückkehr zur vorherigen Version auf.
Der Updater aus 1.3.x beherrscht die neue Signaturprüfung noch nicht.

LOOTVAULT.exe starten. Bei einer neuen Vault fragt ein lokaler Dialog nach einem
Passwort. Ein altes Vault-Passwort bleibt gültig. Nach der Umstellung liegen sein
Hash und die Sitzungen in vault-auth.db. Alte Sicherungskopien können das frühere
Klartextpasswort enthalten. Bei Verlust am PC RESET_VAULTPW.bat ausführen.
Bei LOOTVAULT_PASSWORD verwaltest du das Passwort über die Umgebung.

Inventar, Fotos und Wiederherstellung
Die Vault öffnet das Command Center mit Bestandswert, Stückzahlen, Giveaway-Pool, Box-Monaten und zuletzt erfassten Artikeln. Über die Navigation öffnest du Inventar, Erfassung, Giveaways, Wunschliste, Auswertung, OBS und Update Center. Mit „Artikel erfassen“ einen Eintrag anlegen.
Oben nach Alle, Behalten, Giveaway, Wunschliste oder Nicht mehr vorhanden filtern.
Im Inventar stehen Sammlung und Live-Sync neben der Artikelliste.
Auf schmalen Bildschirmen steht Live-Sync oberhalb des Katalogs.
Liste und Galerie zeigen je 24 Positionen pro Seite. Die Suche erfasst den gesamten
Bestand. Mit der Schrägstrich-Taste (/) springst du in das Suchfeld.
In der Liste und in der Galerie den Bereich direkt am Artikel ändern. Ein Klick
auf Artikelname oder Bild öffnet die Artikelakte mit Bearbeiten und Papierkorb.
„Bearbeiten“ in Liste, Galerie oder Artikelakte öffnet die Direktbearbeitung.
Beim Hover über dem Produktfoto erscheint ein Cyber-3D-Effekt ausschließlich
im Bildbereich. Klick oder Antippen öffnet weiterhin die große Artikelansicht.
„Speichern & schließen“ aktualisiert das Inventar ohne Navigationswechsel.
Bei einem Fehler bleibt der Entwurf offen; beim Abbrechen geänderter Daten
wird nach Bestätigung gefragt.
Auswertung öffnet Statistiken und Box-Monate. OBS-Studio öffnet das Overlay-Setup.
Live-Sync aktualisiert den Bestand regelmäßig von der verbundenen Vault.
Der Schalter steht in der Live-Sync-Karte. „Jetzt abgleichen“ funktioniert unabhängig davon.
Behalten und Giveaway zählen zum Bestand, Wunschliste und Nicht mehr vorhanden
liegen außerhalb. Verkauft und Verschenkt bleiben als Detail erhalten. Vor einer
Änderung prüft die Vault die Artikelversion. Bei Konflikten den Entwurf abgleichen.
Fotos und Vorschaubilder liegen in lootvault.db. Beim ersten Start mit Altdaten
entsteht vorher ein geprüftes SQLite-Backup. Plane freien Platz für Datenbank,
Sicherung und Migration ein. Bei einem defekten Foto nennt das Startprotokoll
die Artikel-ID. Die ursprüngliche Tabelle bleibt erhalten.
Unter Einstellungen > Systemverwaltung kannst du JSON mit Fotos herunterladen und einspielen.
Die Wiederherstellung ersetzt nach Validierung und Sicherung den Bestand. Die
Anmeldung bleibt getrennt. Im Papierkorb lassen sich einzelne Artikel zurückholen
oder nach Bestätigung endgültig löschen. Tägliche Sicherungen bleiben 14 Tage
bzw. 14 Tagesdateien erhalten. Der Updater behält fünf sichtbare Updatesicherungen
und fünf abgeschlossene neue Programm-Snapshots. Manuelle Sicherungen separat
archivieren. LOOTVAULT_EXTERNAL_BACKUP kann einen vorhandenen externen Ordner angeben.

Datenschutz bei lokaler und geteilter Nutzung
Die Anmeldung und Einstellungen > Datenschutz & Verbindungen verlinken /datenschutz.
Im Einstellungsbereich siehst du den aktiven Privatmodus, die EAN-Freigabe,
die aktuelle Vault-Adresse, die Verfügbarkeit der Browser-Kamera und die gespeicherte
HTTPS-Scanner-Adresse. OBS-Setup und Hinweise zum HTTPS-Zugriff sind dort erreichbar.
Konto: Der lokale Anzeigename lässt sich im Konto-Menü ändern. Der Name gilt
für die gemeinsame Vault und ist kein Login-Benutzername.
Einstellungen und andere Dialoge schließen beim Klick auf die freie Außenfläche,
sofern keine Aktion läuft. Such- und Eingabefelder nutzen Uiverse-Neon-Akzente;
die Scrollbars folgen dem gewählten Theme.
Die Creator-Credits mit animierten Kanal-Icons, Versionsangabe, Teamkarten, eigenem
AXIOM-Neon-Cyber-Porträt und Lizenzhinweisen öffnen sich
über Einstellungen > Credits oder über den Link im Fußbereich.
Die Seite beschreibt die Datenverarbeitung der Anwendung und die optionalen Dienste.
Wenn andere die Vault nutzen, ergänze dort die für deinen Betrieb geltenden Angaben.
Dazu datenschutz-betreiber.txt als UTF-8-Textdatei im Vault-Datenordner
(LOOTVAULT_DATA, sonst Programmordner) ablegen. Der Inhalt ist vor Anmeldung
sichtbar. Veröffentliche darin nur die vorgesehenen Kontakt- und Datenschutzangaben.

Privatmodus, EAN, OBS und Fernzugriff
Die Datenschutzeinstellungen gelten für die gesamte Vault. Im Privatmodus sucht
EAN nur im eigenen Inventar. Für öffentliche Produktdaten den Privatmodus ausschalten
und EAN online aktivieren. Online-Recherche benötigt keinen KI-Schlüssel. Für
Fotoerkennung kann ein selbst konfigurierter Ollama-Dienst verwendet werden.
LOOTVAULT_LOCAL_ONLY=1 erzwingt den Privatmodus. Theme und RGB sind gerätebezogen.
OBS und Handy verbinden (Windows-Desktop, eigenes privates Heimnetz):
1. OBS-Studio > Streaming-PC verbinden wählen. Bestätige bei der ersten Einrichtung
   die Windows-Administratorabfrage. LootVault ermittelt die Adresse und startet
   die Scan-Übertragung. Den Scan-Overlay-Link auf den
   Streaming-PC übertragen und in OBS als Browserquelle (800 x 350) einfügen.
2. Für das Handy auf dem Vault-PC Einstellungen > Datenschutz & Verbindungen >
   Heimnetz verbinden öffnen. Wenn die Freigabe aktiv ist, QR-Code scannen und
   im Handy-Browser anmelden. Bei mehreren Netzwerkkarten die passende IP auswählen.
3. Der lokale Server wird kurz neu gestartet. Desktop und mobile Geräte müssen
   sich im eigenen privaten Netzwerk befinden. Als privat eingestuftes Windows-Netz
   ist für die Firewallfreigabe erforderlich.

Die Heimnetzfreigabe lauscht zusätzlich zu localhost auf der ausgewählten privaten
IPv4-Adresse. Sie wird für diesen Datenordner gespeichert. Bei veränderter IP erneut
verbinden. „Heimnetz trennen“ schließt die zusätzliche Schnittstelle. Die Regel
für eingehendes TCP 8765 ist auf die konkrete IP und das private lokale Subnetz
beschränkt. Kein Router-Portforwarding verwenden. HTTP im LAN ist unverschlüsselt.
Die Live-Kamera im Handy-Browser benötigt HTTPS; Fotos per Datei/Kamera können
weiter erfasst werden. Für HTTPS oder eigene Geräte außerhalb des Heimnetzes
kann ein privater HTTPS-Proxy wie Tailscale Serve auf 127.0.0.1:8765 weiterleiten.
Die erstellten OBS-Links vertraulich behandeln; Übertragung deaktivieren widerruft sie.

Live-Scan im Stream:
- Der bisherige Inventar-Link wird zum Scan-Overlay. Bereits eingerichtete Links
  bleiben gültig. Browserquelle in OBS nach dem Update einmal aktualisieren.
- Bei aktiver Freigabe bleibt die Quelle bis zum ersten bestätigten EAN-Scan
  transparent. Barcodefoto, Smart Camera oder USB-Scanner (EAN + Enter im
  Barcodefeld) bzw. EAN-Nachschlagen lösen den Scan aus, nicht das Speichern
  oder Bearbeiten von Inventareinträgen. Unbekannte Produkte zeigen zuerst die EAN.
- Nur der aktuelle Scan enthält Name, EAN, Franchise, Kategorie, Einzelwert
  (falls vorhanden) und passendes Produktfoto. Bei einem bekannten Barcode stammen diese Daten aus
  dem passenden Inventarartikel, niemals aus dem zuletzt gespeicherten Artikel.
- Titel aus der Produktsuche, manuelle Namens-/Kategorieänderungen, Franchise,
  Stückwert und Produktfoto erscheinen automatisch im Overlay des aktiven Scans.
  Die Anzeige aktualisiert sich nach einer kurzen Eingabepause; tatsächliche
  Änderungen starten die gewählte Einblenddauer neu. Bei Bedarf kann „Jetzt
  synchronisieren“ eine noch ausstehende Aktualisierung erneut versuchen.
  Der letzte Stand wird auch beim sofortigen Speichern übernommen. Private
  Notizen, Lagerort sowie Zusatzfotos werden nicht an dieses Overlay gesendet.
  Ein neuer Entwurf, ein anderer Barcode oder „OBS ausblenden“ beendet die
  Synchronisierung des alten Entwurfs.
- Die Anzeige ist standardmäßig 15 Sekunden sichtbar; 0 bleibt bis zum nächsten
  Scan oder „OBS ausblenden“ sichtbar. Dauer/Farbe stehen im Browserquellen-Link.
  Bei bereits eingerichteten Links bleibt die zuvor gewählte Dauer erhalten.
- Der aktuelle Scan liegt nur im Arbeitsspeicher; nächster Scan, Ausblenden,
  Deaktivieren oder Serverneustart verwerfen ihn. Die separate Kameraquelle
  bleibt optional. Sie zeigt nur ausdrücklich dafür freigegebene Fotos.

Docker: .env.example als .env speichern, Passwort setzen, docker compose up --build -d.
Die Standard-Portfreigabe liegt auf 127.0.0.1 und ./data enthält die Daten.

Updates und Diagnose
Seit Version 1.4.0 prüft sowohl der Desktop-Updater als auch LOOTVAULT_UPDATER.exe
die Signatur mit dem bereits installierten Schlüssel. ZIP und .zip.sig gehören
zusammen. Die Installation benötigt deine Bestätigung und eine erfolgreiche Sicherung.
Das Update Center prüft bereits beim Start auf eine neue Version, sofern Online-
Updates und die Startprüfung aktiviert sind. Kein Download ohne Installationstrigger.
Bei Startproblemen launcher.log lesen, bei Updatefehlern update.log. Port 8765,
WebView2, Python, OpenSSH und freien Speicher prüfen. Bei Versionskonflikten den
Artikel erneut öffnen. Die Reichweite von EAN-Anbietern und Preise sind variabel.
Plattformprüfung und Grenzen stehen in TESTBERICHT.txt.


Mehrfachauswahl: einzelne Artikel oder die sichtbare Seite markieren; die Auswahl bleibt über Seiten und Filter erhalten. Markierte Artikel lassen sich nach Bestätigung gemeinsam einem Inventarbereich zuordnen. Unveränderte oder erfolgreiche Artikel werden abgewählt, fehlgeschlagene bleiben markiert. Alle normalen Checkboxen nutzen Neon-Animationen, Live-Sync den neuen Spektrum-Schalter.

Versionsgeschichte
1.0.0  Galerie, Live-Sync, sechs Themes, Credits.
1.0.1  Mobile Quick Save; Online-Treffer eingeklappt.
1.1.0  Bestandsstatus, Sammlung, Boxen, Tools, Creator Mode.
1.1.1  GitHub-Updater, HTTPS-Scanner, Kamerawahl; Settings-Updater-Fix.
1.1.2  Vier neue Themes und erweiterte Credits.
1.1.3  Vordergrund-Fix für das Desktop-Fenster.
1.1.4  Live-Sync-Schalter, manueller Sync, RGB-Status.
1.1.5  Animierte RGB-Rahmen.
1.1.6  Social-Media-Links in Credits.
1.1.7  Neues Branding, Creator-Badge, Kick und Discord.
1.1.8  Alter nativer Launcher und ICO wiederhergestellt.
1.1.9  Unabhängige Updater-EXE und lokale ZIP-Reparatur.
1.1.10 Separater HTTP-Prozess, HTTP-Startprüfung, entkoppelte
       Fensteraktivierung, Kamerafreigabe/Quellenauswahl, Logout oben,
       dauerhafter OBS-Link, bessere Update-Fehlermeldungen, README.

1.1.11 Update Center: Versionsvergleich, Release-Notizen, Dateivorschau,
       Download- und Installationsfortschritt; Design, Backups, Updates und Info & Credits;
       Backup und Wiederherstellung aus Hauptnavigation und Tools entfernt.


1.1.12 Systemverwaltung bündelt Updates und Backups; Design separat;
       eigenständiger Credits-Dialog. Acht zusätzliche Themes (18 insgesamt).
       Creator-Hintergrund mit Schalter und Deckkraft (3–18 %).
       Geprüfter Pflicht-Snapshot vor Dateiaustausch, Abbruch bei Sicherungsfehler,
       Update-Sicherungen in der Backup-Liste.
       Live-Sync: 30-Sekunden-Intervall, Datum/Uhrzeit des letzten Erfolgs.

1.1.13 Fester offizieller Updatekanal; Repository-Feld entfernt; alte
       Repository-Konfiguration ignoriert. Update-Modus und Freigabe bleiben.

1.1.14 Creator-Hintergrund proportional über ganze Fensterfläche;
       Contain/Cover, gespeicherte Ansicht, letzter Sync über Reload,
       geprüfte atomare SQLite-Backups und Restore-Schreibsperre.

1.1.15 Smart Camera: stationärer Scan, Produkt- und Zusatzfotos, optionaler OBS-Fotoversand vor Speicherung, separate OBS-Browserquelle, native Icon-Ressource.

1.1.16 Diagnose-Center, externe SQLite-Sicherungen, Dashboard, begrenzter Thumbnailcache und Revisions-Katalogcache, OBS-Akzent/Anzeigedauer.

1.1.17 OBS-Setup mit getrennten Browserquellen, LAN-/Tailscale-Adresse, gespeicherter Akzentfarbe und Anzeigedauer sowie Inventar-Vorschau.
       Ungültige Zusatzfotodaten blockieren den Katalog nicht mehr.
       Inventar-Overlay versucht hängende Anfragen erneut. Der Updater meldet
       offene Dateien bei unvollständigem Rollback und setzt übrige Dateien zurück.

1.1.18 Lokalbetrieb standardmäßig aktiviert. Websuche und Foto-KI im Lokalbetrieb gesperrt. Einstellungen benennen Aufgabenbereiche klarer.

1.1.19 EAN-Onlineabfrage getrennt vom Lokalmodus. Standardmäßig aktiv,
       überträgt ausschließlich den Barcode an Open Products Facts.
1.1.20 Update-Center erkennt versionierte GitHub-Assets (zum Beispiel
       LOOTVAULT_UPDATE_v1.1.20.zip), ordnet die ZIP dem Release-Tag zu und
       zeigt den tatsächlichen Dateinamen beim Download an. Alte Releases mit
       LOOTVAULT_UPDATE.zip bleiben kompatibel; beim Umstieg auf V1.1.20
       müssen beide Assetnamen mit identischem Inhalt veröffentlicht werden.
1.1.21 Anmeldesperre bereinigt abgelaufene IP-Einträge, ist threadsicher und
       begrenzt den Speicherbedarf bei vielen wechselnden Clientadressen.
1.1.22 Hauptnavigation zeigt den aktiven Filter; Artikelerfassung in klar
       benannte Schritte gegliedert; Live-Scanner und Zusatzdaten einklappbar.
       Backups gruppiert, Update-/Privatmodus-Schalter ausgerichtet und
       OBS-Einrichtung nummeriert und mit klaren Übernahmehinweisen versehen.

1.1.23 Server bindet lokal standardmäßig nur an 127.0.0.1. Docker setzt den
       Container-Host explizit. Neuer GUI-Bereich für privaten Tailscale-
       Fernzugriff und optionale lokale Ollama-KI samt Statusprüfung.
       Proxy-HTTPS von localhost wird für sichere Login-Cookies erkannt.

1.2.0 Vollständiges Vault-Control-Redesign: linke Navigation auf großen
       Bildschirmen, mobile Navigationsleiste, neue Karten-/Abstandslogik,
       klarere Hierarchie und optimierte Einstellungen. Themes, RGB, Privat-
       modus, Fernzugriff, lokale KI und OBS bleiben erhalten. Inventarbereiche
       Behalten/Giveaway/Nicht mehr vorhanden/Wunschliste mit Migration und Filter.

1.2.1 Updatepaket korrigiert: Markdown-Dokumente werden nicht mehr ins
       Installations-ZIP aufgenommen. Dadurch blockiert die Updater-Allowlist
       das Gesamtupdate nicht mehr. OBS-Setup, Link und Inventar-Overlay aus
       dem 1.2.0-Quellstand kommen mit dem vollständigen Paket auf das System.

1.2.2 Versionsanzeige in Fenstertitel, Kopfbereich, Fußzeile und API an
       VERSION.txt angeglichen.

1.2.3 Inventar-Karten: Bereich direkt per Schnellwahl ändern. Giveaway,
       Behalten, Nicht mehr vorhanden und Wunschliste stehen ohne Öffnen des
       Bearbeitungsformulars zur Verfügung. Bestandsänderungen werden vor
       kritischen Wechseln bestätigt und mit Versionsprüfung gespeichert.

1.2.4 Versionsanzeige im Fenstertitel, in der Oberfläche und in der API
       auf den Release-Stand angeglichen.

1.2.5 Release-Build übernimmt die Versionsnummer aus VERSION.txt automatisch
       in Fenstertitel, Kopfbereich, Fußzeile und API-Metadaten. Der Build
       bricht ab, falls eine erwartete Versionsstelle fehlt oder doppelt ist.

1.3.0 Gesamt-GUI neu gestaltet: Übersicht, Inventar und Artikelerfassung
       sind getrennte Arbeitsbereiche. Seitenleiste bündelt Giveaway-Pool,
       Sammlung & Tools, Export und Einstellungen; auf Mobilgeräten erscheint
       die Navigation als untere Leiste. Themes, RGB, OBS, Updates und Backups
       bleiben über ihre gewohnten Bereiche erreichbar.


1.4.0 Signierte Updates mit lokaler Bestätigung und separater Erstinstallation.
      scrypt-Passwörter und einzeln widerrufbare Sitzungen. Der Server erzwingt
      den Privatmodus und die EAN-Freigabe für alle Geräte. Fotos und Vorschaubilder
      liegen als BLOBs in SQLite. Katalog und CSV arbeiten ohne Fotodaten. JSON
      wird artikelweise gesichert und wiederhergestellt. Preise werden in Cent
      gespeichert. Inventarbereiche sind verbindlich, veraltete Änderungen werden
      abgefangen. Endgültiges Löschen im Papierkorb, begrenzte Updatesicherungen,
      Paketprüfsummen für Python, automatisierte Tests und Windows-Build.
1.5.0  Neue Inventaroberfläche mit horizontaler Navigation, Register, Galerie,
       Bereichsfiltern und Artikelakte. Neue Anmeldung, Erfassung und Auswertung.
1.6.0  Neues Carbon-Grün-Layout mit Seitennavigation und Bestandskennzahlen.
       Live-Sync als animierter und tastaturbedienbarer Schalter.
       Datenschutzhinweise vor und nach Anmeldung mit optionalen Betreiberangaben.
1.7.0  Spectrum-Oberfläche mit neuer Anmeldung, Inventar-Navigation und Credits.
       Datenschutz & Verbindungen wieder sichtbar. Aktuelle Vault- und
       Scanner-Adresse, Kamera-Status und Eingaben zum Privatmodus auf einer Seite.
       Liste und Galerie zeigen 24 Artikel pro Seite, Suche mit / öffnen.
1.8.0  Heimnetz-Assistent für OBS und Handy in der Desktop-App. Automatische
       Adressauswahl, gezielte Windows-Firewallfreigabe, sofort nutzbarer OBS-Link
       und Handy-QR-Code. Gespeicherte LAN-Freigabe, lokale Rückfallverbindung.
1.9.0  Live-Scan-Overlay statt zuletzt gespeicherten Inventarartikels. EAN-Scan per
       Foto, Smart Camera oder USB-Scanner / Enter löst die Anzeige aus. Nur der
       aktuelle Artikel mit EAN, optionalem Einzelwert und passendem Foto wird
       übertragen; keine Boxensumme. Aktuellen Scan ergänzen und ausblenden,
       bestehender OBS-Link bleibt gültig. Alte Scan-Fotos und verspätete
       Aktualisierungen werden abgewiesen.
1.9.1  Scan-Overlay übernimmt Titel, Franchise, Kategorie, Stückwert und Hauptfoto
       automatisch bei Eingabe, Produktsuche und Übernahme von Suchtreffern.
       Geänderte Angaben starten die Anzeigedauer neu; unveränderte Daten oder
       private Notizen nicht. Gebündelte Änderungen und Sequenzprüfung sichern
       die Reihenfolge; sofortiges Speichern übernimmt den letzten Stand.
       Neue Creator-Credits mit lokalen Icons für alle acht Kanäle, Projekt-
       und Teamkarten, Versionsbadge und Motto.
1.9.2  Integriertes Update Center mit automatischer, abschaltbarer Startprüfung,
       sichtbarer Update-Karte, Versionsvergleich, Release-Notizen und Fortschritt.
       Keine doppelte Anfrage beim Öffnen der Einstellungen, keine stille Installation.
       Erfolgreiche Desktop-Updates starten die App automatisch neu; Reparatur-
       Updater bleibt erhalten. AXIOM erhält ein eigenes Neon-Cyber-Porträt.
1.9.3  Abgerundete Theme-Scrollbars, lokaler Konto-Anzeigename, Uiverse-
       Social-Tooltips und Neon-Eingaben, sicheres Schließen per Außenklick.
       Neon-Checkboxen, Mehrfachauswahl und gemeinsame Bereichszuordnung,
       neuer Live-Sync-Spektrum-Schalter.

1.9.30 Entwicklungsbuild (Beta): Command Center mit echten Bestandskennzahlen,
       Box-Monaten, Bereichsverteilung, zuletzt erfassten Artikeln und Schnellzugriff.
       Neue Desktop-Seitenleiste, responsive Navigation, Update Center als Hauptansicht.
       Signaturprüfung, Sicherung, Rollback und automatischer Neustart unverändert.

1.9.31 Direktbearbeitung: Bearbeiten in Liste, Galerie und Artikelakte öffnet
       ein Dialogfenster. Speichern schließt den Dialog und erhält Filter und
       Seite; Versionskonflikte behalten den Entwurf, Abbruch schützt Änderungen.
       Animierte Uiverse-Bildvorschau in Liste und Galerie, Originalfoto bei Bedarf.

1.9.32 RGB-Rahmen für Command Center, Inventar- und Systemboxen; aktiver
       Menüstreifen synchronisiert mit der RGB-Geschwindigkeit. Online-Update
       nach Bestätigung ohne separates Installationsfenster im Hintergrund,
       automatischer Neustart und unveränderte Sicherheitsprüfung.

1.9.33 Cyber-Fotokarte ersetzt überlagernde Hover-Vorschau; Bearbeiten und
       Auswahl bleiben in Liste und Galerie sichtbar und erreichbar.
       Update-Benachrichtigungspunkt und automatischer Vorabdownload mit
       Signaturprüfung, Installation weiterhin nur nach Bestätigung.

1.9.34 Laufender Vorabdownload stoppt beim Deaktivieren der Online-Updates.
       Teildateien werden gelöscht; Installation weiterhin nur nach Bestätigung.

1.9.35 Unboxing-Modus mit Box-Monat, Warteschlange und manuellem OBS-Reveal.
       Box-Rückblick mit Preis-Herkunft; privater Giveaway-Verlauf mit Status
       und Ursprungsbox. Bestehende Inventare werden gesichert und migriert.
