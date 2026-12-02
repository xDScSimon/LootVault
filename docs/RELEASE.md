## Handy und Streaming-PC einfacher verbinden

- **OBS-Studio → Streaming-PC verbinden** richtet die Heimnetzfreigabe am Vault-PC ein, bestimmt die lokale Adresse und erzeugt die Browserquellen-Links. In OBS bleibt nur das Einfügen des kopierten Links als Browserquelle.
- **Geräte verbinden & Datenschutz → Heimnetz verbinden** zeigt die Adresse und einen QR-Code für den Handy-Browser. Scanne den Code und melde dich in der Vault an.
- Bei der ersten Einrichtung erscheint die Windows-Administratorabfrage für eine gezielte Firewallfreigabe im privaten lokalen Netzwerk. Der Desktop-Server bleibt über localhost erreichbar und lauscht zusätzlich auf der ausgewählten lokalen IPv4-Adresse.
- Die Einstellung bleibt gespeichert. Falls sich die IP-Adresse ändert, wähle die passende Adresse und verbinde erneut. Über „Heimnetz trennen“ beendest du den LAN-Zugriff.
- Für die Live-Kamera auf dem Handy wird eine HTTPS-Verbindung benötigt. Das Heimnetz nutzt HTTP. Der bestehende Tailscale-/HTTPS-Zugang und die manuelle OBS-Adresse bleiben verfügbar.

**Update ab v1.4.0** – Öffne Einstellungen → Systemverwaltung → Software-Updates. Für die Erstinstallation und für den Umstieg von v1.3.x gilt die [Installationsanleitung](https://github.com/xDScSimon/LootVault/blob/v1.8.0/README.txt).
