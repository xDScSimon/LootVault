"""Read-only connection check, does not print passwords or send pictures."""
import importlib, json, os, urllib.request, urllib.error, sys, re
from urllib.parse import urlparse

def check(label, fn):
    try:
        print(label + ': ' + str(fn()), flush=True)
    except Exception as e:
        print(label + ': FEHLER ' + type(e).__name__ + ' ' + str(e)[:200], flush=True)

def ollama():
    url=os.environ.get('LOOTVAULT_OLLAMA_URL','http://127.0.0.1:11434').rstrip('/')
    with urllib.request.urlopen(url+'/api/tags',timeout=5) as r: names=[x['name'] for x in json.load(r)['models']]
    model=os.environ.get('LOOTVAULT_OLLAMA_MODEL','qwen2.5vl:3b')
    return 'Modell vorhanden' if model in names else 'Modell fehlt: '+model

def main():
    from pathlib import Path
    print('LOOTVAULT '+(Path(__file__).parent/'VERSION.txt').read_text().strip()+' – Diagnose (keine Bestandsaenderung)',flush=True)
    print('Python: '+sys.version.split()[0],flush=True)
    for module in ('fastapi','uvicorn','PIL','zxingcpp','ddgs','webview','pystray'):
        check(module,lambda m=module: 'OK' if importlib.import_module(m) else 'FEHLER')
    from reset_password import auth_store
    store = auth_store()
    if not store.database.exists() or store.privacy()['local']:
        print('Privatmodus aktiv. Diagnose nur lokal durchgeführt.')
        return
    check('Ollama',ollama)
    if not store.privacy()['ean_online']:
        return
    code=input('EAN fuer Online-Test (Enter = 5054903896081): ').strip() or '5054903896081'
    if not re.fullmatch(r'[0-9]{8,14}',code): print('Ungueltige EAN'); return
    from web_research import research
    check('Online-Abfrage',lambda: json.dumps({k:v for k,v in research(barcode=code).items() if k in ('diagnostics','warning','conflict')},ensure_ascii=False))
if __name__=='__main__': main()
