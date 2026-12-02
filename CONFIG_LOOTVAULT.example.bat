@echo off
rem Optional: copy to CONFIG_LOOTVAULT.bat and customize.
rem set "LOOTVAULT_OLLAMA_MODEL=qwen2.5vl:3b"
rem set "LOOTVAULT_OLLAMA_URL=http://127.0.0.1:11434"

rem Fernzugriff: Standard ist localhost. Für das Heimnetz den Desktop-Assistenten verwenden.
rem Tailscale Serve benötigt keine Änderung.
rem Direkter LAN-Zugriff ist unverschlüsseltes HTTP und sollte vermieden werden.
rem Nur falls nötig und mit privater Firewallfreigabe aktivieren:
rem set "LOOTVAULT_HOST=0.0.0.0"

rem Optional: existing absolute external folder, no password in this file.
rem set "LOOTVAULT_EXTERNAL_BACKUP=E:\LootVaultBackups"

rem Optional: Privatmodus fuer alle Geraete fest vorgeben
rem set "LOOTVAULT_LOCAL_ONLY=1"
rem Separater bestehender Datenordner (absoluter Pfad):
rem set "LOOTVAULT_DATA=D:\LootVault-Daten"
