# Datenschutz beim Betrieb von LootVault

Die Seite `/datenschutz` ist auch vor der Anmeldung erreichbar. Sie beschreibt die Anwendung und ihre optionalen Verbindungen. Bei einer bereitgestellten Installation ergänzt der Betreiber die Angaben zu seinem eigenen Betrieb.

Lege dafür die Datei `datenschutz-betreiber.txt` als UTF-8 im Vault-Datenordner ab. Das ist `LOOTVAULT_DATA` oder ohne separate Einstellung der Programmordner. In Docker ist es der eingebundene Datenordner. Beim nächsten Seitenaufruf erscheint der Text unter „Wer betreibt diese Vault?“. Die Seite zeigt bis zu 32.768 Zeichen als Klartext an. Lege in der Datei ausschließlich Angaben ab, die für Besucher der Anmeldeseite bestimmt sind.

Wenn für den Betrieb die DSGVO gilt, ergänze die für deine konkrete Installation zutreffenden Informationen. Art. 13 nennt unter anderem:

- Name und Kontakt der verantwortlichen Stelle und gegebenenfalls Kontakt der Datenschutzbeauftragten.
- Zwecke und Rechtsgrundlagen der Verarbeitung. Bei berechtigten Interessen benenne das konkrete Interesse.
- Empfänger und gegebenenfalls Drittlandübermittlungen samt einschlägigen Garantien.
- Speicherdauer oder Kriterien für deren Festlegung, einschließlich Protokollen, Sicherungen und Löschabläufen.
- Rechte und Kontakt für Anfragen, Beschwerdemöglichkeit und gegebenenfalls einen Hinweis zum Widerruf von Einwilligungen.
- Welche Angaben für den Dienst erforderlich sind, welche Folgen die Nichtbereitstellung hat und gegebenenfalls Informationen zu automatisierten Entscheidungen.

Berücksichtige auch den konkret eingesetzten HTTPS-Proxy, VPN-Anbieter, Hosting-Dienst sowie externe Sicherungsziele und aktivierte Online-Funktionen. Prüfe bei bereitgestellten Installationen die Speicherung und den Zugriff auf Browser-Daten anhand der tatsächlichen Konfiguration.

[DSGVO auf EUR-Lex](https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX%3A32016R0679) · [§ 25 TDDDG](https://www.gesetze-im-internet.de/ttdsg/__25.html)
