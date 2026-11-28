"""Local-only password reset. Does not touch inventory."""
import getpass, os, socket, sys
from pathlib import Path

def main():
    root = Path(__file__).resolve().parent
    if os.environ.get('LOOTVAULT_PASSWORD'):
        print('LOOTVAULT_PASSWORD ist gesetzt. Passwort in der Umgebungsvariable bzw. Konfiguration aendern.')
        return 1
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex(('127.0.0.1',8765)) == 0:
            print('Server auf Port 8765 laeuft noch. Windows neu starten und vor LOOTVAULT zuerst dieses Tool aufrufen.')
            return 1
    new=getpass.getpass('Neues VaultPW (mind. 8 Zeichen): ').strip()
    if len(new)<8 or len(new)>256 or new!=getpass.getpass('Wiederholen: ').strip():
        print('Passwoerter stimmen nicht ueberein oder Laenge ungueltig. Nichts geaendert.'); return 1
    data=Path(os.environ.get('LOOTVAULT_DATA',str(root)))
    data.mkdir(parents=True,exist_ok=True)
    secret=data/'login.secret'
    tmp=data/'login.reset.tmp'
    tmp.write_text(new,encoding='utf-8'); tmp.replace(secret)
    print('Passwort gespeichert. Bestand unveraendert. Jetzt LOOTVAULT.exe starten.')
    return 0

if __name__=='__main__': sys.exit(main())
