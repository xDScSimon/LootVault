LOOTVAULT 1.3.0 – Neu gestaltete Oberfläche, Fernzugriff und lokale KI
============================================================
xDScSimon × AXIOM / ChatGPT – Development Division
Your Loot. Your Rules.
Stand: 30.11.2026 | Windows x64, Webapp und Docker

WICHTIG: Reparaturstand nach bestätigtem funktionierendem Browserbetrieb.
Desktop- und HTTP-Prozess sind jetzt getrennt. Windows/WebView2 muss
noch praktisch getestet werden. Die Haupt-EXE enthält jetzt eine neue Icon-Ressource; der Startcode bleibt unverändert.

1. INSTALLATION UND MANUELLE REPARATUR
------------------------------------------------------------
Voraussetzungen: Python 3.10+ und Microsoft WebView2 Runtime für das
Desktop-Fenster. Die EXE ist ein Launcher, keine portable Einzeldatei.
Beim ersten Start wird eine Python-Umgebung (.venv) eingerichtet und
Bibliotheken werden installiert; dafür ist Internet nötig.

- Alle offenen Entwürfe speichern, soweit möglich. Server und Updater
  vollständig beenden. Bei hängenden Prozessen Windows neu starten.
- Den gesamten bisherigen Ordner und ggf. externen Datenordner sichern.
- Originales Programm-ZIP direkt in den vorhandenen Ordner entpacken,
  in dem LOOTVAULT.exe liegt. Programmdateien ersetzen.
- Persönliche Dateien nicht löschen: lootvault.db, login.secret,
  update_channel.json, CONFIG_LOOTVAULT.bat, .env, backups/ und ggf. data/.
  Fotos sind Bestandteil der Datenbank bzw. JSON-Sicherungen.
- LOOTVAULT.exe starten. Alle mitgelieferten Programmdateien zusammenlassen.

Bei Neuinstallation: ZIP in einen eigenen Ordner entpacken. Nach dem
ersten erfolgreichen Serverstart steht das Passwort in login.secret.
Bei einem Umzug persönliche Daten und Konfiguration übernehmen, nicht
 die alte .venv. LOOTVAULT_DATA kann einen externen Datenordner festlegen.
WebView2: https://developer.microsoft.com/microsoft-edge/webview2/
Die EXE ist nicht digital signiert; keine Sicherheitssoftware deaktivieren.

2. STARTPROBLEME – SYSTEMATISCHE DIAGNOSE
------------------------------------------------------------
Der Server funktioniert beim separaten Start auf dem Nutzer-PC. Der
Desktop-Start ist die eingegrenzte Fehlerquelle. Der neue Start wartet
auf HTTP 200 /login und protokolliert die WebView-Schritte in launcher.log.
Bitte nicht auf Verdacht Daten löschen oder mehrfach die EXE starten.

A) launcher.log und update.log im Programmordner ansehen. Die letzten
   relevanten Zeilen zur Diagnose weitergeben; Passwörter und Token schwärzen.
B) Nach Neustart und nur wenn kein Update läuft: Falls die Datei
   .update-in-progress noch existiert, in .update-in-progress.old umbenennen.
C) In einer Eingabeaufforderung im Programmordner ausführen:
      SERVER_LOOTVAULT.bat
   Wenn der Server läuft, im Browser http://127.0.0.1:8765 öffnen.
   Ist die Seite erreichbar, funktioniert zumindest der HTTP-Server.
   Server anschließend mit Strg+C beenden.
D) Im selben CMD-Fenster ausführen:
      DESKTOP_LOOTVAULT.bat
   Fehlermeldungen aus der Konsole weitergeben. Dieser Start benötigt
   die vorhandene .venv; fehlt sie, ist die Einrichtung noch nicht erfolgt.
E) Wenn keine neuen Logs entstehen: Windows-Sicherheit > Schutzverlauf
   überprüfen. Wenn Port 8765 belegt ist, nicht wahllos Prozesse beenden;
   vorhandene LOOTVAULT-Instanz über das Tray öffnen oder sauber schließen.

3. UPDATE-MANAGER UND GITHUB
------------------------------------------------------------
Im Desktop-Fenster: Einstellungen > Systemverwaltung > Nach Updates suchen.
Alternativ über das Tray-Menü oder unabhängig über LOOTVAULT_UPDATER.exe.
Fest hinterlegte offizielle Quelle: xDScSimon/LootVault
https://github.com/xDScSimon/LootVault/releases

update_channel.json: enabled = true/false,
mode = ask (vor Installation fragen) oder auto (beim Start automatisch).
Ab V1.1.13 ist das Repository nicht mehr in der Oberfläche editierbar.
Ein alter repository-Eintrag wird ignoriert und beim Speichern entfernt.
Der Quellcode, GitHub-Account und lokale ZIPs bleiben Vertrauensgrenzen.
Empfehlung während der Fehlerdiagnose: ask.

Unabhängiger Updater: LOOTVAULT_UPDATER.exe im Programmordner starten,
während Hauptprogramm und Server beendet sind. Python mit tkinter erforderlich,
kein WebView2 oder laufender Server nötig. GitHub prüfen oder Lokale ZIP wählen.
Versionsvergleich, Release-Notizen und Dateivorschau vor Installation. Download
zeigt tatsächliche Bytes, Entpacken und Installieren tatsächliche Dateizahlen.
Sicherung/Prüfung ohne messbaren Gesamtumfang werden als laufend angezeigt.
Nach Abschluss LOOTVAULT starten oder Fenster schließen. Lokale gleiche oder
neuere Version erlaubt; Downgrades werden abgewiesen. Das Desktop-Update zeigt
Downloadfortschritt und übergibt die Installation an ein separates Fenster.
Beim ersten Update von 1.1.10 erscheint noch der bisherige Dialog; das neue
Update Center steht nach Installation von 1.1.11 zur Verfügung. Bei älteren
Versionen mit blockiertem CHANGELOG.txt: freigegebene Reparaturdatei oder
manuelle Installation verwenden. Siehe REPARATUR_UPDATER.txt.

Der Updater prüft Version, zulässige Dateinamen und online den SHA-256-Digest.
Ab installiertem V1.1.12 erstellt der Updater zwingend vor dem Dateiaustausch
eine geprüfte SQLite-Sicherung (inkl. Fotos), Kopien relevanter Konfigurationen
und aller zu ersetzenden Programmdateien in .update-backups. Ein Sicherungsfehler
bricht das Update vor der ersten Änderung ab. Zusätzlich erscheint ein
before-update-*.db unter Systemverwaltung > Backups (als JSON exportierbar).
LOOTVAULT_DATA wird aus der Umgebung bzw. einer einfachen SET-Anweisung
in CONFIG_LOOTVAULT.bat ermittelt. Uneindeutige oder fehlende konfigurierte
Datenpfade blockieren die Installation. Externe Datenordner separat sichern. Browserprofile,
frühere Backups und ungespeicherte Entwürfe sind nicht Teil dieser Sicherung.
Beim Upgrade von V1.1.10 oder dem ursprünglichen V1.1.11-Paket gilt noch die alte Sicherungsroutine. Vorab den gesamten Programm- und ggf. externen Datenordner sichern oder die separat bereitgestellte update_install.py einsetzen.
Protokoll: update.log. Bei Kopierfehlern erfolgt ein Rücksetzen der Programmdateien;
Bei einem unvollständigen Rollback nennt das Update-Protokoll die betroffenen
Dateien und den Sicherungsordner. Bei Stromausfall oder Prozessabbruch ist
keine automatische Wiederherstellung garantiert.
SHA-256 ist keine unabhängige Code-Signatur. Nur vertrauenswürdige Pakete
installieren; GitHub-Konto mit Mehrfaktor-Authentifizierung schützen.

Release veröffentlichen (erst nach erfolgreichem Praxistest): öffentliches
Repository, regulärer Release, Tag vX.Y.Z passend zu VERSION.txt im ZIP,
LOOTVAULT_UPDATE_vX.Y.Z.zip als echtes Release-Asset anhängen; X.Y.Z muss
dem Tag und VERSION.txt im ZIP entsprechen (zum Beispiel
LOOTVAULT_UPDATE_v1.1.22.zip). Neue Releases benötigen kein zweites Asset
mit dem alten Namen LOOTVAULT_UPDATE.zip; ältere Releases mit diesem Namen
bleiben kompatibel. GitHub muss den SHA-256-Digest des Assets über die
Release-API bereitstellen.
Niemals den persönlichen Installationsordner oder Daten veröffentlichen.
Bei Docker/Serverbetrieb Programmdateien manuell aktualisieren.
Siehe auch UPDATE_EINRICHTEN.txt; bei widersprüchlichen alten Versionsangaben
gilt diese README für V1.2.0.

4. HANDY, SCANNER UND OLLAMA
------------------------------------------------------------
Lokalbetrieb ist standardmäßig aktiv. Foto-KI und allgemeine Websuche bleiben ausgeschaltet. Die EAN-Abfrage ist separat und standardmäßig aktiviert. Dabei wird nur der Barcode an Open Products Facts gesendet, niemals das Foto. Unter Einstellungen > Design > Privatmodus kannst du EAN-Onlineabfrage ausschalten. Dann wird nur noch dein eigenes Inventar durchsucht. Für Foto-KI und allgemeine Websuche muss der Lokalbetrieb bewusst ausgeschaltet werden.

Im Heimnetz: PC und iPhone im selben Netz, Server starten, LAN-Adresse
aus HANDY_ADRESSE.txt in Safari öffnen (http://IP-DES-PC:8765), anmelden.
TCP 8765 nur im privaten, vertrauenswürdigen Netz in der Firewall zulassen.
HTTP ist unverschlüsselt. Fotoaufnahme funktioniert auch ohne HTTPS.
Safari > Teilen > Zum Home-Bildschirm für das App-Symbol.

Produkt fotografieren, Barcode fotografieren oder Galeriebild auswählen.
Erkannte Daten prüfen, Preis korrigieren, speichern. Der Speicherbutton
steht weiter oben und bleibt mobil beim Scrollen sichtbar. Online-Treffer
sind mobil eingeklappt. Allgemeine Websuche kann übersprungen werden;
lokale Erkennung und EAN-Datenbankabfrage werden weiterhin abgewartet.
Barcodefoto ist kein Produktfoto; Vorderseite separat fotografieren.
Serienmodus behält den Box-Monat bei und führt zurück zum Foto-Button.

Inventarbereiche: Jeder Artikel kann Behalten, Giveaway, Nicht mehr vorhanden
oder Wunschliste zugeordnet werden. Der neue Filter im Inventar trennt diese
Bereiche zusätzlich zum Verwendungsstatus und Bestandsfilter. Alte Artikel
werden beim ersten Start nach vorhandenem Status und Bestand einsortiert.

Ollama ist optional. Standardmodell: qwen2.5vl:3b; Standardadresse:
http://127.0.0.1:11434. Modell über INSTALL_KI.bat oder
  ollama pull qwen2.5vl:3b
installieren. Bereits vorhandenes Modell nicht erneut laden. Ollama muss
im Hintergrund laufen. Kein kostenpflichtiger KI-API-Key notwendig.
Eigene Modell-/Serveradresse in CONFIG_LOOTVAULT.bat (Beispieldatei vorhanden).
Prüfen in PowerShell: ollama list; ollama ps; optional
  Invoke-RestMethod http://127.0.0.1:11434/api/tags

Online-Recherche: EAN-Abfrage über öffentliche Produktdatenbanken,
Websuche über inoffizielle DDGS-Bibliothek und getrennte Suchanbieter.
Nur Suchdaten (Name, Franchise, EAN), keine Fotos, gehen an Suchanbieter.
Produkt- und Preisvorschläge sind nicht garantiert; Suchdienste können
Anfragen limitieren, Daten können falsch sein. Manuelle Preise werden
nicht automatisch überschrieben. Quelle und widersprüchliche Treffer prüfen.
REPAIR_SCANNER.bat, REPAIR_WEBSEARCH.bat und DIAGNOSE_LOOTVAULT.bat helfen
bei fehlenden Bibliotheken oder Suchproblemen (.venv erforderlich).

5. HTTPS UND FERNZUGRIFF
------------------------------------------------------------
Der Desktop-Server bindet standardmäßig nur an 127.0.0.1. Tailscale auf PC und iPhone installieren und im selben privaten Tailnet verbinden. Auf dem PC:
  tailscale serve --bg 8765
  tailscale serve status
HTTPS bei Aufforderung aktivieren. Die ausgegebene HTTPS-Adresse unter
Sammlung & Tools > Handyzugriff per QR-Code hinterlegen. Auf dem iPhone
über die HTTPS-Adresse anmelden und Live-Barcode (HTTPS) öffnen.
„Kameras freigeben / suchen“ antippen und Kamerazugriff erlauben.
Automatik, Rückkamera, Frontkamera oder erkannte USB-/andere Kameras
auswählen, dann Live-Barcode starten. Bei aktivem Scanner startet
ein Quellenwechsel den Scanner neu. Die Auswahl wird pro Browser/Origin
gespeichert. iOS entscheidet, welche Geräte einzeln sichtbar werden.
Normale Fotoaufnahme verwendet weiterhin die Kameraauswahl des Betriebssystems.
Browser-Unterstützung nötig.
Kein Tailscale Funnel und keine öffentliche Router-Portfreigabe einschalten. Der Fernzugriff ist nur für Geräte im eigenen Tailnet vorgesehen. Für absichtlichen LAN-Zugriff muss LOOTVAULT_HOST=0.0.0.0 lokal gesetzt und die Firewall auf das private Netzwerk beschränkt werden; HTTP im LAN ist unverschlüsselt.
PC und Server müssen erreichbar sein und laufen. Keine Offline-Erfassung.

6. INVENTAR, GALERIE UND LIVE-SYNC
------------------------------------------------------------
Liste und Galerie umschaltbar, Fotos vergrößerbar, bis zu vier Fotos pro
Artikel, Lagerort, Zustand, Kategorien, Duplikaterkennung, Wunschliste,
Boxenarchiv, Statistiken, Achievements, Papierkorb und PDF über Druckdialog.
Bestandsstatus pro Position: Noch vorhanden / Nicht mehr vorhanden.
Der Inventarbereich lässt sich direkt auf jeder Artikelkarte über „Direkt zuordnen“ ändern. Giveaway bleibt im aktiven Bestand; Wunschliste und „Nicht mehr vorhanden“ zählen nicht dazu. Rückkehr in „Behalten“ nimmt den Artikel wieder in den aktiven Bestand auf.
Archivierte Artikel behalten Bilder und historischen Wert; zählen nicht
zum aktuellen Bestand. Der Schalter betrifft alle Stücke einer Position;
für Teilabgänge die Anzahl ändern oder eine separate Position erfassen.
Wünsche zählen nicht zum Bestand. Achievements basieren auf aktuellen Daten
und können wieder verloren gehen; Monatswerte sind bekannte Schätzwerte,
keine historische Marktpreiskurve.

Live-Sync im Kopfbereich: AN = automatischer Änderungscheck alle 30 Sekunden,
AUS = keine automatischen Abfragen; Jetzt synchronisieren = einmaliger Abgleich
auch bei AUS. Eigene Speichervorgänge aktualisieren die Ansicht weiterhin.
Datum und Uhrzeit des letzten erfolgreichen Abgleichs (auch unveränderter
Bestand) werden sichtbar angezeigt. Bei Pause oder Fehler bleibt der letzte
erfolgreiche Zeitpunkt stehen. Bei Fensterfokus wird zusätzlich geprüft.
RGB pulsierend = aktiv, grau pulsierend = pausiert, rot = Verbindungsfehler
bei aktivem Sync. Einstellungen sind pro Browser/Origin gespeichert.
Entwürfe bleiben erhalten; bei konkurrierender Bearbeitung Daten neu öffnen
und Änderungen abgleichen. Hintergrund-Tabs können verzögert sein.

7. CREATOR MODE / OBS AUF ZWEITEM PC
------------------------------------------------------------
Sammlung & Tools > Creator Mode / OBS > OBS-Setup öffnen.
Box-Monat wählen. Für einen zweiten PC die LAN- oder Tailscale-Adresse des
LOOTVAULT-PCs inklusive Schema und ggf. Port eintragen. Wenn OBS dieselbe
Adresse wie der Browser verwenden kann, Feld leer lassen.
Akzentfarbe und Anzeigedauer einstellen und in der Vorschau ausprobieren
(0 Sekunden = dauerhaft). Die Vorschau verwendet Beispieldaten.
Übertragung aktivieren, Inventar-Link kopieren und in OBS als Browserquelle
hinzufügen (empfohlen 800 x 350 Pixel). Smart-Camera-Fotos verwenden die
zweite Browserquelle. Adresse, Farbe und Dauer speichert der aktuelle Browser.
Nach einer Änderung dieser Werte den aktualisierten Link in OBS übernehmen.
Beide Rechner müssen sich erreichen. Beide Links vertraulich behandeln.
Nur freigegebene Boxdaten (letzter Artikel, Hauptfoto, Stückpreis, Monatswert)
werden angezeigt; OBS aktualisiert unabhängig von der Live-Sync-Einstellung.
Ab V1.1.10 bleibt der Overlay-Token nach Serverneustart erhalten.
Bei Deaktivierung wird er widerrufen; erneute Aktivierung erzeugt einen
neuen Token. Einmal nach dem Update aktivieren. creator_state.json ist privat
und gehört zur Datensicherung, niemals auf GitHub veröffentlichen. Das Inventar-Overlay unterstützt eine optionale Ausblendzeit.
Das Overlay gibt keinen Sound aus.

8. DESIGN, CREDITS UND DESKTOP-FENSTER
------------------------------------------------------------
Neue Hauptnavigation mit getrennten Ansichten für Übersicht, Inventar und Artikelerfassung. Giveaway-Pool, Sammlung & Tools, Export und Einstellungen sind klar gruppiert. Auf Mobilgeräten wandert die Navigation in eine untere Leiste.
Einstellungen > Design: 18 Themes (Toxic Vault, Cyberpunk, Obsidian, Arctic,
Crimson, Minimal, Neon Tokyo, Nordic Frost, Solar Flare, Midnight Amethyst,
Sakura Night, Emerald Matrix, Deep Ocean, Graphite Gold, Blood Moon,
Electric Violet, Aurora Borealis, Copper Forge),
eigene Farben, animierte RGB-Rahmen mit Geschwindigkeitswahl.
Creator-Hintergrund: Originalportrait, standardmäßig 8 %, einstellbar 3–18 %
oder vollständig abschaltbar; Einstellung pro Browser/Gerät.
Das Logo skaliert über die gesamte Fensterfläche ohne Verzerrung.
Ganzes Logo (Standard) oder Fenster ausfüllen (ggf. Randbeschnitt).
Der Modus wird pro Browser gespeichert. Separates Credits-Fenster mit
Creator-Badge und Social-Links (einschließlich Kick und Discord).
Das Web- und Login-Branding sowie das native Windows-Icon sind aktualisiert.
Der Windows-Explorer kann ein älteres Icon zwischengespeichert haben.
Reduzierte Bewegung wird berücksichtigt.
Das Fenster wird beim Start und Wiederöffnen kurz nach vorne geholt;
Windows kann die Fokusübernahme verweigern. Kein dauerhaftes Always-on-top.
Abmelden befindet sich in einer separaten Kopfzeile oben rechts.
Beim Schließen: Ja = Fenster und Server beenden; Nein = Tray, Server bleibt
aktiv; Abbrechen = Fenster offen. Ollama läuft unabhängig weiter.

9. BACKUPS, PASSWORT UND DOCKER
------------------------------------------------------------
Tägliche SQLite-Sicherungen bei laufendem Server (bis zu 14 Tagesdateien).
Einstellungen > Systemverwaltung > Backups: Sicherung anlegen, auflisten und als JSON herunterladen.
Vor Updates automatisch erzeugte Sicherungen werden ab installiertem V1.1.12
als before-update-*.db angezeigt. Diese werden nicht durch die tägliche
14-Tage-Rotation gelöscht; Speicherplatz regelmäßig prüfen.
Die Backup- und Wiederherstellungsaktionen liegen nicht mehr in der Hauptnavigation.
Vor JSON-Wiederherstellung fragt die Oberfläche nach Bestätigung; der Server
erstellt eine SQLite-Sicherung des vorherigen Bestands.
JSON enthält Fotos; CSV nicht. Wiederherstellung ersetzt den Bestand;
vorher sichern. Lokale Backups zusätzlich auf externes Medium kopieren.
Automatische externe SQLite-Sicherungen benötigen ein konfiguriertes Ziel
(siehe Abschnitt 13). Es gibt keine Mehrbenutzerverwaltung.
Passwort bei beendetem Server mit RESET_VAULTPW.bat ändern (mind. 8 Zeichen)
oder in der Oberfläche. LOOTVAULT_PASSWORD als Umgebungsvariable hat Vorrang.
Docker: .env.example als .env kopieren und konfigurieren, dann
  docker compose up -d --build
Daten unter data/. Standardbindung 127.0.0.1:8765; für HTTPS über Tailscale werden Proxy-Header
auf localhost vertraut. Für Fernzugriff sicheren
Reverse-Proxy oder Tailscale nutzen. Ollama muss vom Container erreichbar sein.

10. KURZER CHANGELOG
------------------------------------------------------------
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

1.1.11 Update Center mit Release-Notizen, Dateivorschau und Fortschritt;
       Einstellungen mit Design, Backups, Updates und Info & Credits;
       verpflichtende Update-Sicherung mit Abbruch bei Sicherungsfehlern.

1.1.12 Systemverwaltung, eigenständige Credits, acht neue Themes,
       Creator-Hintergrund, erweiterte Pflichtsicherung vor Updates,
       Live-Sync alle 30 Sekunden mit sichtbarem Datum und Uhrzeit.

1.1.13 Fest hinterlegter Online-Updatekanal; keine editierbare Repository-Adresse.
1.1.14 Skalierbarer Creator-Hintergrund, zwei Darstellungsmodi,
       letzter Sync über Reload hinweg, atomare geprüfte Backups und
       Schreibsperre zwischen Wiederherstellungssicherung und Datenwechsel.

1.1.15 Smart Camera, zusätzliche Produktfotos, OBS-Fotoversand und natives Icon.
1.1.16 Systemdiagnose, externe SQLite-Sicherungen, Dashboard, Katalog- und
       Thumbnailcache sowie Akzentfarbe und Anzeigedauer für das OBS-Overlay.
1.1.17 OBS-Setup mit getrennten Browserquellen und Vorschau; robustere
       Behandlung alter Fotodaten, hängender Overlay-Anfragen und Rollbacks.
1.1.18 Lokalbetrieb standardmäßig aktiv; Websuche und Foto-KI im Lokalbetrieb
       gesperrt; Einstellungsbereiche klarer benannt.
1.1.19 EAN-Onlineabfrage separat schaltbar; standardmäßig aktiv und sendet
       ausschließlich den Barcode an Open Products Facts.
1.1.20 Versionsbezogene GitHub-Updatepakete; alte Assetnamen bleiben kompatibel.
1.1.21 Anmeldesperre speicherbegrenzt, abgelaufene Einträge werden entfernt,
       parallele Versuche werden threadsicher verarbeitet.
1.1.22 Hauptnavigation mit aktivem Filterstatus; Artikelerfassung in Produktdaten,
       Fotos/Barcode, Erkennung, Live-Scanner und Zusatzdaten gegliedert.
       Wartungs-Backups einklappbar gruppiert, OBS-Setup nummeriert und
       Einstellungen mobil besser lesbar.

1.3.0 Komplettes GUI-Redesign mit Seitenleiste, getrennten Arbeitsbereichen,
       mobilem Navigationsmenü und klar gruppierten Hauptaktionen.

11. TESTSTAND UND BEKANNTE GRENZEN
------------------------------------------------------------
V1.1.22: siehe TESTBERICHT.txt. Linux-seitige Syntax-, API-, Update- und
Anmeldesperrenprüfungen bestanden. Windows-Desktop, native Updater-EXE,
WebView2, GitHub-Live-Installation und physische Kameras müssen auf Zielhardware
geprüft werden. Es gibt keine digitale Code-Signatur und keine
Mehrbenutzerverwaltung.

12. SMART CAMERA / DROIDCAM / OBS (1.1.15)
------------------------------------------------------------
DroidCam auf Handy und PC installieren, Handy verbinden, virtuelle Kamera
in Windows starten. In LOOTVAULT Smart Camera: Kameras freigeben/suchen,
DroidCam auswählen, Live-Scanner öffnen. Nur eine Anwendung sollte die
Kamera öffnen, falls der Treiber keine parallele Nutzung unterstützt.
Auto-Scan erkennt EAN, pausiert nach Treffer, Kamera bleibt offen.
Produktfoto und bis zu 3 Zusatzfotos direkt aus dem Videostream aufnehmen.
Manuell neu scannen oder Auto-Scan nach dem Speichern wieder einschalten.
KI-Erkennung und Recherche nutzen die vorhandenen Optionen.
Zoom, Licht, Autofokus nur wenn Browser und Kameratreiber sie bereitstellen.
OBS: Im OBS-Setup den Smart-Camera-Fotolink kopieren und als separate
Browserquelle hinzufügen. Adresse für den Streaming-PC und den Umgang
mit den Links beschreibt Abschnitt 7.
In Smart Camera ausdrücklich automatisches Senden aktivieren oder
Hauptfoto manuell senden. Nur aufgenommene Fotos, kein Livevideostream.
Das Foto bleibt im Serverspeicher maximal 10 Minuten sichtbar und wird
bei Deaktivierung, Neuaktivierung, Serverneustart oder Ausblenden entfernt.
OBS fragt alle 500 ms ab (Netzwerkverzögerung möglich).
Windows-Icon: neue PE-Ressource; bei altem Symbol Explorer/Taskleisten-
Verknüpfung aktualisieren. Windows-Start und DroidCam-Hardware nicht getestet.


13. DIAGNOSE, EXTERNE BACKUPS UND PERFORMANCE (1.1.16)
Einstellungen > Systemverwaltung: Systemdiagnose und externe Sicherung.
Für externe Sicherungen vorhandenen Ordner auf NAS/USB/Netzlaufwerk anlegen.
In CONFIG_LOOTVAULT.bat lokal z. B. set "LOOTVAULT_EXTERNAL_BACKUP=E:\LootVaultBackups" eintragen. Server neu starten.
Bei direktem Python-/Docker-Start die Umgebungsvariable entsprechend setzen.
Tagesbackup automatisch beim Serverstart und stündliche Prüfung; manuelle zusätzliche Sicherungen möglich. Externe Sicherungen enthalten SQLite inkl. Fotos, keine Passwörter oder Programmdateien. Externe Dateien werden nicht automatisch gelöscht. Das Ziel muss außerhalb des Programm- und Datenordners liegen; die tatsächliche physische Trennung selbst prüfen.
Dashboard unter der Statistik ausklappen. Neueste Einträge nach ID, keine historische Preisentwicklung.
OBS: Inventar-Overlay-Link mit Akzentfarbe und Anzeigedauer anpassen und in OBS übernehmen.
Katalogcache nach Revision, begrenzter Thumbnailcache (8 MiB / 128 Einträge).
Nicht enthalten: signierte Updates, eigenständiger Rollback, Offline-Sync, vollständiger OBS-Editor.
