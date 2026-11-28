import sqlite3, json, csv, io, os, math
from contextlib import contextmanager, closing
from collections import OrderedDict
from threading import RLock
import shutil, sys, importlib.util
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, HTMLResponse, Response
import secrets, hmac, hashlib, time, base64, urllib.request, urllib.error, re
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get('LOOTVAULT_DATA',str(ROOT)))
DATA.mkdir(parents=True,exist_ok=True)
DB=DATA/'lootvault.db'
secretfile=DATA/'login.secret'
if not secretfile.exists():
 secretfile.write_text(secrets.token_urlsafe(24),encoding='utf-8')
def read_password():
 raw=secretfile.read_bytes()
 return raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig').strip()
PASSWORD=(os.environ.get('LOOTVAULT_PASSWORD') or read_password()).strip()
if not PASSWORD: raise RuntimeError('Vault-Passwort leer. RESET_VAULTPW.bat verwenden.')
KEY=hashlib.sha256(('lootvault-session:'+PASSWORD).encode()).digest()
INSTANCE=hashlib.sha256(os.path.normcase(str(ROOT)).encode('utf-8')).hexdigest()
print('LOOTVAULT login: admin | Passwort: '+('aus Umgebungsvariable' if os.environ.get('LOOTVAULT_PASSWORD') else 'siehe '+str(secretfile)),flush=True)
app=FastAPI(title='LOOTVAULT',version='1.2.2',docs_url=None,redoc_url=None,openapi_url=None)
def sign(value): return hmac.new(KEY,value.encode(),hashlib.sha256).hexdigest()
def valid(token):
 try:
  expires,sig=token.split('.')
  return int(expires)>time.time() and hmac.compare_digest(sig,sign(expires))
 except (ValueError,AttributeError): return False
@app.middleware('http')
async def guard(request:Request,call_next):
 path=request.url.path
 if request.method not in ('GET','HEAD'):
  origin=request.headers.get('origin')
  if origin and origin.split('://',1)[-1]!=request.headers.get('host'): return JSONResponse({'detail':'Origin nicht erlaubt'},403)
 if not path.startswith('/overlay/') and path not in ('/login','/manifest.webmanifest','/sw.js','/icon.png','/favicon.ico') and not valid(request.cookies.get('lv_session','')):
  return JSONResponse({'detail':'Bitte anmelden'},401) if path.startswith('/api/') else RedirectResponse('/login',303)
 response=await call_next(request)
 response.headers['Cache-Control']='no-store'
 response.headers['X-Content-Type-Options']='nosniff'
 response.headers['Referrer-Policy']='no-referrer'
 response.headers['X-Frame-Options']='SAMEORIGIN' if path=='/api/creator/preview' else 'DENY'
 return response
@app.get('/login')
def login_page(): return FileResponse(ROOT/'login.html',headers={'X-LootVault-Instance':INSTANCE})
class Login(BaseModel):
 password:str
attempts={}
attempts_lock=RLock()
attempts_checks=0
MAX_ATTEMPT_IPS=4096
def _allow_login_attempt(ip,now):
 global attempts_checks
 with attempts_lock:
  recent=[t for t in attempts.get(ip,[]) if now-t<60]
  if len(recent)>=8:
   attempts[ip]=recent
   return False
  recent.append(now)
  attempts[ip]=recent
  attempts_checks+=1
  # Periodic pruning avoids an unbounded per-request scan while keeping stale
  # client addresses out of this in-memory rate-limit table.
  if attempts_checks%128==0:
   for address,times in list(attempts.items()):
    active=[t for t in times if now-t<60]
    if active: attempts[address]=active
    else: attempts.pop(address,None)
  if len(attempts)>MAX_ATTEMPT_IPS:
   oldest=min(attempts,key=lambda address:max(attempts[address],default=0))
   attempts.pop(oldest,None)
  return True
@app.post('/login')
def login(body:Login,request:Request):
 ip=request.client.host if request.client else 'unknown'; now=time.time()
 if not _allow_login_attempt(ip,now): raise HTTPException(429,'Zu viele Versuche; 60 Sekunden warten')
 if not hmac.compare_digest(body.password.strip().encode(),PASSWORD.encode()): raise HTTPException(401,'Falsches Passwort')
 with attempts_lock: attempts.pop(ip,None)
 expiry=str(int(now+7*86400)); response=JSONResponse({'ok':True})
 response.set_cookie('lv_session',expiry+'.'+sign(expiry),httponly=True,samesite='strict',secure=request.url.scheme=='https',max_age=7*86400)
 return response
@app.post('/api/logout')
def logout():
 response=JSONResponse({'ok':True}); response.delete_cookie('lv_session'); return response
@app.get('/manifest.webmanifest')
def manifest(): return FileResponse(ROOT/'manifest.webmanifest',media_type='application/manifest+json')
@app.get('/sw.js')
def worker(): return FileResponse(ROOT/'sw.js',media_type='application/javascript')
@app.get('/icon.png')
def icon(): return FileResponse(ROOT/'icon.png')
@app.get('/favicon.ico')
def favicon(): return FileResponse(ROOT/'LOOTVAULT.ico',media_type='image/x-icon')
@app.get('/api/config')
def config(): return {'ai':True,'local':True}
class Scan(BaseModel):
 photo:str=Field(max_length=4000000)
 name:str=''
 barcode:str=''
def image_bytes(photo):
 if not re.match(r'^data:image/(jpeg|png|webp);base64,',photo): raise HTTPException(400,'Bitte ein Foto aufnehmen')
 try: return base64.b64decode(photo.split(',',1)[1],validate=True)
 except ValueError: raise HTTPException(400,'Ungültiges Foto')
@app.post('/api/scan')
def scan(body:Scan):
 try:
  import zxingcpp
  from PIL import Image
 except ImportError:
  raise HTTPException(503,'Barcode-Bibliothek fehlt. REPAIR_SCANNER.bat ausführen.')
 try:
  with Image.open(io.BytesIO(image_bytes(body.photo))) as im:
   if im.width*im.height>16000000: raise HTTPException(400,'Foto zu groß')
   codes=zxingcpp.read_barcodes(im.convert('RGB'))
  return {'codes':list(dict.fromkeys(x.text for x in codes if re.fullmatch(r'[0-9]{8,14}',x.text)))}
 except HTTPException: raise
 except Exception: raise HTTPException(400,'Foto konnte nicht gelesen werden')
def lookup_code(code,local_only=False):
 code=code.strip()
 if not re.fullmatch(r"[0-9]{8,14}",code): return {'source':'none'}
 with connect() as c:
  rows=c.execute('SELECT name,franchise,category,barcode FROM items WHERE barcode=? AND deleted=0 ORDER BY id DESC',(code,)).fetchall()
 if rows: return dict(rows[0]) | {'source':'Inventar','duplicates':len(rows)}
 if local_only: return {'source':'none','local_only':True}
 # Open Products Facts is a community database; coverage is not guaranteed.
 try:
  req=urllib.request.Request('https://world.openproductsfacts.org/api/v2/product/'+code+'.json?fields=product_name,product_name_de,brands,categories',headers={'User-Agent':'LootVault/2.1 personal inventory'})
  with urllib.request.urlopen(req,timeout=8) as r: result=json.load(r)
  product=result.get('product',{}); name=product.get('product_name_de') or product.get('product_name')
  if name: return {'name':name,'notes':product.get('brands',''),'source':'Open Products Facts','barcode':code}
 except urllib.error.HTTPError as e:
  if e.code==404: return {'source':'none'}
  return {'source':'none','warning':'Öffentliche Produktdatenbank antwortet mit HTTP '+str(e.code)+'.'}
 except Exception: return {'source':'none','warning':'Öffentliche Produktdatenbank nicht erreichbar.'}
 return {'source':'none'}
@app.get('/api/lookup/{code}')
def lookup(code:str,local:bool=False): return lookup_code(code,local_only=local)
@app.post('/api/identify')
def identify(body:Scan):
 raw=image_bytes(body.photo)
 payload={'model':os.environ.get('LOOTVAULT_OLLAMA_MODEL','qwen2.5vl:3b'),'stream':False,'format':'json','messages':[{'role':'user','content':'Identifiziere den Merchandise-Artikel anhand des Fotos. Lies sichtbaren Text. Gib nur JSON mit name, franchise, category (Figur, Kleidung, Plüschtier, Tasse, Poster, Gaming, Schlüsselanhänger, Sammlerartikel, Sonstiges), notes zurück. Unbekanntes leer lassen, nichts erfinden. Keine Preise.','images':[base64.b64encode(raw).decode()]}]}
 try:
  req=urllib.request.Request(os.environ.get('LOOTVAULT_OLLAMA_URL','http://127.0.0.1:11434').rstrip('/')+'/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
  with urllib.request.urlopen(req,timeout=180) as r: result=json.load(r)
  out=json.loads(result['message']['content'])
  return {k:v[:500] for k,v in out.items() if k in ('name','franchise','category','notes') and isinstance(v,str)} | {'source':'Ollama (lokaler Vorschlag)'}
 except urllib.error.HTTPError as e:
  raise HTTPException(503,'Ollama antwortet mit HTTP '+str(e.code)+'. Modell qwen2.5vl:3b und launcher.log prüfen.')
 except urllib.error.URLError:
  raise HTTPException(503,'Ollama nicht erreichbar. Hintergrunddienst und Port 11434 prüfen.')
 except TimeoutError:
  raise HTTPException(504,'Ollama braucht zu lange. Modell prüfen und erneut versuchen.')
 except Exception:
  raise HTTPException(503,'Ollama hat keine verwertbare Antwort geliefert. Erneut mit einem klaren Produktfoto versuchen.')
class ResearchRequest(BaseModel):
 name:str=Field(default='',max_length=300)
 franchise:str=Field(default='',max_length=120)
 barcode:str=Field(default='',max_length=40)
@app.post('/api/research')
def online_research(body:ResearchRequest):
 from web_research import research
 return research(body.name,body.franchise,body.barcode)

class PasswordChange(BaseModel):
 old:str
 new:str=Field(min_length=8,max_length=256)
@app.post('/api/password')
def change_password(body:PasswordChange):
 global PASSWORD,KEY
 if os.environ.get('LOOTVAULT_PASSWORD'): raise HTTPException(409,'Passwort wird per Umgebungsvariable verwaltet.')
 if not hmac.compare_digest(body.old.strip().encode(),PASSWORD.encode()): raise HTTPException(400,'Altes Passwort falsch')
 new=body.new.strip()
 if len(new)<8: raise HTTPException(400,'Mindestens 8 Zeichen ohne Rand-Leerzeichen')
 tmp=secretfile.with_suffix('.tmp'); tmp.write_text(new,encoding='utf-8'); tmp.replace(secretfile)
 PASSWORD=new; KEY=hashlib.sha256(('lootvault-session:'+PASSWORD).encode()).digest()
 return {'ok':True}

@contextmanager
def connect():
 with closing(sqlite3.connect(DB, timeout=15)) as c:
  c.row_factory=sqlite3.Row
  with c: yield c
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, month TEXT NOT NULL, name TEXT NOT NULL, franchise TEXT, category TEXT, qty INTEGER, price REAL, status TEXT, barcode TEXT, notes TEXT, photo TEXT)')
 # Migrate existing databases without touching article photos or other fields.
 if 'in_stock' not in {r['name'] for r in c.execute('PRAGMA table_info(items)')}:
  c.execute('ALTER TABLE items ADD COLUMN in_stock INTEGER NOT NULL DEFAULT 1 CHECK(in_stock IN (0,1))')
  c.execute("UPDATE items SET in_stock=0 WHERE status IN ('Verschenkt','Verkauft')")
 columns={r['name'] for r in c.execute('PRAGMA table_info(items)')}
 if 'inventory_group' not in columns:
  c.execute("ALTER TABLE items ADD COLUMN inventory_group TEXT NOT NULL DEFAULT 'Behalten'")
  c.execute("UPDATE items SET inventory_group=CASE WHEN status='Wunschliste' THEN 'Wunschliste' WHEN status='Giveaway' AND in_stock=1 THEN 'Giveaway' WHEN in_stock=0 OR status IN ('Verschenkt','Verkauft') THEN 'Nicht mehr vorhanden' ELSE 'Behalten' END")
 for col,definition in [('location',"TEXT NOT NULL DEFAULT ''"),('condition',"TEXT NOT NULL DEFAULT ''"),('extra_photos',"TEXT NOT NULL DEFAULT '[]'"),('deleted',"INTEGER NOT NULL DEFAULT 0")]:
  if col not in columns:
   c.execute(f'ALTER TABLE items ADD COLUMN {col} {definition}')
 # Persistent change counter: every insert, update, delete (including restore).
 c.execute('CREATE TABLE IF NOT EXISTS vault_revision (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL)')
 c.execute('INSERT OR IGNORE INTO vault_revision VALUES (1,0)')
 for action in ('INSERT','UPDATE','DELETE'):
  c.execute(f'CREATE TRIGGER IF NOT EXISTS vault_rev_{action.lower()} AFTER {action} ON items BEGIN UPDATE vault_revision SET revision=revision+1 WHERE id=1; END')
def valid_photo_reference(value):
 return isinstance(value,str) and len(value)<=4000000 and bool(re.match(r'^data:image/(jpeg|png|webp);base64,',value))

def read_extra_photos(value):
 try: photos=json.loads(value or '[]')
 except (ValueError,TypeError): return []
 if not isinstance(photos,list): return []
 return [photo for photo in photos[:3] if valid_photo_reference(photo)]

def serializable_item(row):
 item=dict(row)
 value=item.get('extra_photos')
 photos=read_extra_photos(value)
 try:
  if json.loads(value or '[]')==photos and isinstance(value,str): return item
 except (ValueError,TypeError): pass
 item['extra_photos']=json.dumps(photos)
 return item

class Item(BaseModel):
 month:str=Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$'); name:str=Field(min_length=1,max_length=300); franchise:str=''; category:str='Sonstiges'; qty:int=Field(default=1,ge=1,le=2**63-1); price:float|None=Field(default=None,ge=0,allow_inf_nan=False); status:str='Sammlung'; barcode:str=''; notes:str=''; photo:str=Field(default='',max_length=4000000)
 in_stock:bool=True
 location:str=Field(default='',max_length=200)
 condition:str=Field(default='',max_length=100)
 extra_photos:str=Field(default='[]',max_length=12000000)
 inventory_group:str=Field(default='Behalten',pattern=r'^(Behalten|Giveaway|Nicht mehr vorhanden|Wunschliste)$')
 deleted:bool=False
 @model_validator(mode='after')
 def normalize_stock(self):
  if 'inventory_group' not in self.model_fields_set:
   if self.status=='Giveaway' and self.in_stock: self.inventory_group='Giveaway'
   elif self.status=='Wunschliste': self.inventory_group='Wunschliste'
   elif not self.in_stock or self.status in ('Verschenkt','Verkauft'): self.inventory_group='Nicht mehr vorhanden'
  if self.inventory_group=='Giveaway': self.status='Giveaway'; self.in_stock=True
  elif self.inventory_group=='Wunschliste': self.status='Wunschliste'; self.in_stock=False
  elif self.inventory_group=='Nicht mehr vorhanden': self.in_stock=False
  else:
   if self.status in ('Giveaway','Verschenkt','Verkauft','Wunschliste'): self.status='Sammlung'
   self.in_stock=True
  try:
   photos=json.loads(self.extra_photos)
   if not isinstance(photos,list) or len(photos)>3 or not all(valid_photo_reference(x) for x in photos): raise ValueError()
  except (ValueError,TypeError): raise ValueError('Maximal drei Zusatzfotos im Bildformat erlaubt')
  return self
fields=list(Item.model_fields)
@app.get('/')
def home(): return FileResponse(ROOT/'index.html')
@app.get('/api/items')
def items():
 with connect() as c: return [serializable_item(r) for r in c.execute('SELECT * FROM items WHERE deleted=0 ORDER BY month DESC,id DESC')]
def row_version(row):
 return hashlib.sha256(json.dumps(dict(row),ensure_ascii=False,sort_keys=True).encode()).hexdigest()
@app.get('/api/revision')
def revision():
 with connect() as c: return {'revision':c.execute('SELECT revision FROM vault_revision WHERE id=1').fetchone()[0]}
catalog_lock=RLock()
catalog_cache=None
@app.get('/api/catalog')
def catalog():
 global catalog_cache
 with connect() as c:
  c.execute('BEGIN')
  rev=c.execute('SELECT revision FROM vault_revision WHERE id=1').fetchone()[0]
  with catalog_lock:
   if catalog_cache is not None and catalog_cache['revision']==rev: return catalog_cache
  rows=[]
  for row in c.execute('SELECT * FROM items WHERE deleted=0 ORDER BY month DESC,id DESC'):
   x=dict(row); x['version']=row_version(row); photo=x.pop('photo') or ''
   x['photo_key']=hashlib.sha256(photo.encode()).hexdigest()[:20] if re.match(r'^data:image/(jpeg|png|webp);base64,',photo) else ''
   extras=read_extra_photos(x.pop('extra_photos')); x['extra_keys']=[hashlib.sha256(v.encode()).hexdigest()[:20] for v in extras]; rows.append(x)
 result={'revision':rev,'items':rows}
 with catalog_lock:
  if catalog_cache is None or catalog_cache['revision']<=rev: catalog_cache=result
 return result
@app.get('/api/items/{id}')
def get_item(id:int):
 with connect() as c: row=c.execute('SELECT * FROM items WHERE id=? AND deleted=0',(id,)).fetchone()
 if row is None: raise HTTPException(404,'Artikel nicht mehr vorhanden.')
 return serializable_item(row)|{'version':row_version(row)}
thumbnail_lock=RLock()
thumbnail_cache=OrderedDict()
thumbnail_bytes=0
@app.get('/api/items/{id}/photo')
def item_photo(id:int, thumb:bool=False, slot:int=0):
 global thumbnail_bytes
 with connect() as c: row=c.execute('SELECT photo,extra_photos FROM items WHERE id=? AND deleted=0',(id,)).fetchone()
 if row is None: raise HTTPException(404,'Kein Produktfoto')
 photos=[row['photo']]+read_extra_photos(row['extra_photos'])
 if slot<0 or slot>=len(photos) or not photos[slot]: raise HTTPException(404,'Kein Produktfoto')
 key=hashlib.sha256(photos[slot].encode()).digest() if thumb else None
 if key is not None:
  with thumbnail_lock:
   if key in thumbnail_cache:
    thumbnail_cache.move_to_end(key); return Response(thumbnail_cache[key],media_type='image/jpeg')
 from PIL import Image, ImageOps
 try:
  raw=image_bytes(photos[slot])
  with Image.open(io.BytesIO(raw)) as im:
   if im.width*im.height>16000000: raise ValueError('image too large')
   im=ImageOps.exif_transpose(im).convert('RGB')
   if thumb: im.thumbnail((480,480))
   out=io.BytesIO(); im.save(out,format='JPEG',quality=84 if thumb else 92)
  payload=out.getvalue()
  if key is not None and len(payload)<=8*1024*1024:
   with thumbnail_lock:
    if key not in thumbnail_cache:
     thumbnail_cache[key]=payload; thumbnail_bytes+=len(payload)
     while thumbnail_bytes>8*1024*1024 or len(thumbnail_cache)>128:
      _,discard=thumbnail_cache.popitem(last=False); thumbnail_bytes-=len(discard)
  return Response(payload,media_type='image/jpeg')
 except Exception: raise HTTPException(404,'Produktfoto nicht lesbar')
@app.post('/api/items')
def add(item:Item):
 item.deleted=False
 with connect() as c:
  cur=c.execute(f'INSERT INTO items ({",".join(fields)}) VALUES ({",".join("?" for _ in fields)})',[getattr(item,k) for k in fields]); return {'id':cur.lastrowid}
@app.put('/api/items/{id}')
def edit(id:int,item:Item,request:Request):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  previous=c.execute('SELECT * FROM items WHERE id=? AND deleted=0',(id,)).fetchone()
  if previous is None: raise HTTPException(404,'Artikel wurde gelöscht.')
  expected=request.headers.get('if-match')
  if expected and expected!=row_version(previous): raise HTTPException(409,'Artikel wurde auf einem anderen Gerät geändert. Entwurf bleibt erhalten; bitte Änderungen abgleichen und Artikel erneut öffnen.')
  if 'in_stock' not in item.model_fields_set and item.status not in ('Verschenkt','Verkauft','Wunschliste'): item.in_stock=bool(previous['in_stock'])
  item.deleted=False
  for k in ('location','condition','extra_photos','inventory_group'):
   if k not in item.model_fields_set: setattr(item,k,previous[k])
  cur=c.execute(f'UPDATE items SET {",".join(k+"=?" for k in fields)} WHERE id=?',[getattr(item,k) for k in fields]+[id]);
  if not cur.rowcount: raise HTTPException(404)
 return {'ok':True}
class StockChange(BaseModel):
 in_stock:bool
@app.patch('/api/items/{id}/stock')
def change_stock(id:int,body:StockChange,request:Request):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute('SELECT * FROM items WHERE id=? AND deleted=0',(id,)).fetchone()
  if row is None: raise HTTPException(404,'Artikel wurde gelöscht.')
  if request.headers.get('if-match')!=row_version(row): raise HTTPException(409,'Artikel wurde auf einem anderen Gerät geändert. Bitte erneut prüfen.')
  status=row['status']
  if body.in_stock and status in ('Verschenkt','Verkauft','Wunschliste'): status='Sammlung'
  group=('Giveaway' if status=='Giveaway' else 'Wunschliste' if status=='Wunschliste' else 'Behalten') if body.in_stock else ('Wunschliste' if status=='Wunschliste' else 'Nicht mehr vorhanden')
  c.execute('UPDATE items SET in_stock=?,status=?,inventory_group=? WHERE id=?',(int(body.in_stock),status,group,id))
 return {'ok':True}
@app.patch('/api/items/{id}/group')
async def change_inventory_group(id:int,request:Request):
 try:
  payload=await request.json()
 except Exception: raise HTTPException(422,'Ungültige Zuordnung.')
 group=payload.get('inventory_group') if isinstance(payload,dict) else None
 allowed=('Behalten','Giveaway','Nicht mehr vorhanden','Wunschliste')
 if group not in allowed: raise HTTPException(422,'Ungültiger Inventarbereich.')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute('SELECT * FROM items WHERE id=? AND deleted=0',(id,)).fetchone()
  if row is None: raise HTTPException(404,'Artikel wurde gelöscht.')
  if request.headers.get('if-match')!=row_version(row): raise HTTPException(409,'Artikel wurde auf einem anderen Gerät geändert. Bitte erneut prüfen.')
  status=row['status']; in_stock=bool(row['in_stock'])
  if group=='Giveaway': status='Giveaway'; in_stock=True
  elif group=='Wunschliste': status='Wunschliste'; in_stock=False
  elif group=='Nicht mehr vorhanden': in_stock=False
  else:
   if status in ('Giveaway','Verschenkt','Verkauft','Wunschliste'): status='Sammlung'
   in_stock=True
  c.execute('UPDATE items SET inventory_group=?,status=?,in_stock=? WHERE id=?',(group,status,int(in_stock),id))
 return {'ok':True}
@app.delete('/api/items/{id}')
def remove(id:int,request:Request):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  previous=c.execute('SELECT * FROM items WHERE id=? AND deleted=0',(id,)).fetchone()
  if previous is None: raise HTTPException(404,'Artikel wurde bereits gelöscht.')
  expected=request.headers.get('if-match')
  if expected and expected!=row_version(previous): raise HTTPException(409,'Artikel wurde auf einem anderen Gerät geändert. Bitte erneut prüfen.')
  c.execute('UPDATE items SET deleted=1 WHERE id=?',(id,))
 return {'ok':True}
@app.get('/api/export')
def export():
 out=io.StringIO(); w=csv.writer(out,delimiter=';'); cols=['id']+[k for k in fields if k not in ('photo','extra_photos','deleted')]; w.writerow(cols)
 for r in items(): w.writerow([("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v) for v in [r[k] for k in cols]])
 return StreamingResponse(iter(['\ufeff'+out.getvalue()]),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=lootvault.csv'})
@app.get('/api/backup')
def backup():
 with connect() as c: rows=[serializable_item(r) for r in c.execute('SELECT * FROM items ORDER BY id')]
 return StreamingResponse(iter([json.dumps(rows,ensure_ascii=False)]),media_type='application/json',headers={'Content-Disposition':'attachment; filename=lootvault-backup.json'})
def verified_backup(target):
 import tempfile
 target=Path(target)
 fd,name=tempfile.mkstemp(prefix='.backup-',suffix='.tmp',dir=target.parent)
 os.close(fd); tmp=Path(name)
 try:
  with connect() as source, closing(sqlite3.connect(tmp)) as dest:
   source.backup(dest)
   if dest.execute('PRAGMA quick_check').fetchall()!=[('ok',)]: raise RuntimeError('SQLite-Sicherung ungueltig')
  tmp.replace(target)
 finally:
  tmp.unlink(missing_ok=True)

@app.post('/api/restore')
def restore(data:list[Item]):
 from datetime import datetime
 folder=DATA/'backups'; folder.mkdir(exist_ok=True)
 target=folder/('before-restore-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.db')
 # Reserve the writer lock before taking the snapshot on a separate read connection.
 # No concurrent writer can change the inventory between snapshot and replacement.
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  try: verified_backup(target)
  except Exception as e:
   print('Restore backup failed:',e,flush=True)
   raise HTTPException(500,'Sicherung vor Wiederherstellung fehlgeschlagen. Bestand unveraendert.') from e
  c.execute('DELETE FROM items'); c.executemany(f'INSERT INTO items ({",".join(fields)}) VALUES ({",".join("?" for _ in fields)})',[[getattr(i,k) for k in fields] for i in data])
 return {'ok':True}
def daily_backup():
 from datetime import date
 folder=DATA/'backups'; folder.mkdir(exist_ok=True)
 target=folder/f'{date.today()}.db'
 if not target.exists(): verified_backup(target)
 for old in sorted(folder.glob('????-??-??.db'))[:-14]: old.unlink(missing_ok=True)

external_lock=RLock()
external_last={'status':'pending','last':None}
def external_directory():
 value=os.environ.get('LOOTVAULT_EXTERNAL_BACKUP','').strip()
 if not value: return None
 folder=Path(value).expanduser()
 if not folder.is_absolute(): raise ValueError('Externer Pfad muss absolut sein')
 folder=folder.resolve()
 if folder==DATA.resolve() or folder==ROOT.resolve() or folder.is_relative_to(DATA.resolve()) or folder.is_relative_to(ROOT.resolve()): raise ValueError('Separaten Sicherungsordner außerhalb von LOOTVAULT verwenden')
 if not folder.is_dir(): raise ValueError('Sicherungsziel nicht erreichbar')
 return folder

def external_backup(force=False):
 from datetime import datetime
 with external_lock:
  try:
   folder=external_directory()
   if folder is None: return {'configured':False,'status':'disabled','last':None}
   prefix='lootvault-'+INSTANCE[:12]+'-'
   now=datetime.now(); day=now.strftime('%Y%m%d')
   daily=folder/(prefix+day+'.db')
   target=folder/(prefix+now.strftime('%Y%m%d-%H%M%S-%f')+'.db') if force else daily
   if force or not target.exists(): verified_backup(target)
   else:
    with closing(sqlite3.connect(target.resolve().as_uri()+'?mode=ro',uri=True)) as c:
     if c.execute('PRAGMA quick_check').fetchall()!=[('ok',)]: raise RuntimeError('Externe Tagesdatei beschädigt; manuelle Sicherung verwenden')
   external_last.update(status='ok',last=datetime.fromtimestamp(target.stat().st_mtime).isoformat(timespec='seconds'))
   return {'configured':True,**external_last,'name':target.name}
  except Exception as e:
   external_last.update(status='error'); print('External backup failed:',type(e).__name__,flush=True)
   if force: raise HTTPException(503,'Externe Sicherung fehlgeschlagen. Ziel und Schreibrechte lokal prüfen.') from e
   return {'configured':True,**external_last}

@app.get('/api/external-backup')
def external_status():
 configured=bool(os.environ.get('LOOTVAULT_EXTERNAL_BACKUP','').strip())
 with external_lock: return {'configured':configured,**external_last} if configured else {'configured':False,'status':'disabled','last':None}

@app.post('/api/external-backup')
def external_now():
 if not os.environ.get('LOOTVAULT_EXTERNAL_BACKUP','').strip(): raise HTTPException(409,'Externen Sicherungspfad zuerst lokal konfigurieren.')
 return external_backup(True)

@app.get('/api/diagnostics')
def diagnostics():
 import platform
 checks=[]
 def add(name,status,detail): checks.append({'name':name,'status':status,'detail':detail})
 add('HTTP-Server','ok','Antwort von LOOTVAULT '+app.version)
 try:
  with connect() as c: ok=c.execute('PRAGMA quick_check').fetchall(); count=c.execute('SELECT COUNT(*) FROM items WHERE deleted=0').fetchone()[0]
  add('SQLite','ok' if len(ok)==1 and ok[0][0]=='ok' else 'error',str(count)+' aktive Positionen; Integritätsprüfung')
 except Exception: add('SQLite','error','Datenbankprüfung fehlgeschlagen')
 try:
  free=shutil.disk_usage(DATA).free; add('Speicherplatz','ok' if free>=512*1024**2 else 'warning',str(round(free/1024**3,2))+' GiB frei')
 except OSError: add('Speicherplatz','warning','Nicht ermittelbar')
 for name,module in [('Barcode','zxingcpp'),('Bildverarbeitung','PIL'),('Websuche','ddgs')]:
  present=importlib.util.find_spec(module) is not None; add(name,'ok' if present else 'warning','Bibliothek vorhanden' if present else 'Bibliothek fehlt')
 try:
  url=os.environ.get('LOOTVAULT_OLLAMA_URL','http://127.0.0.1:11434').rstrip('/')
  with urllib.request.urlopen(url+'/api/tags',timeout=3) as r: models=[x['name'] for x in json.loads(r.read(2*1024*1024))['models']]
  model=os.environ.get('LOOTVAULT_OLLAMA_MODEL','qwen2.5vl:3b'); add('Ollama','ok' if model in models else 'warning','Modell verfügbar' if model in models else 'Konfiguriertes Modell fehlt')
 except Exception: add('Ollama','warning','API nicht erreichbar oder ungültige Antwort')
 ext=external_status(); add('Externe Sicherung','ok' if ext['status']=='ok' else 'warning', ('Letzte Prüfung fehlgeschlagen; ' if ext['status']=='error' else '')+('Letzter Erfolg: '+ext['last'] if ext.get('last') else ('Noch keine erfolgreiche Sicherung' if ext['configured'] else 'Nicht konfiguriert')))
 add('Updatekanal','ok','Offizieller Kanal fest hinterlegt; kein Live-Download geprüft')
 return {'version':app.version,'python':sys.version.split()[0],'platform':platform.system(),'checks':checks}

@app.on_event('startup')
async def backup_start():
 import asyncio
 async def loop():
  while True:
   try: await asyncio.to_thread(daily_backup)
   except Exception as e: print('Backup error:',e)
   if os.environ.get('LOOTVAULT_EXTERNAL_BACKUP','').strip():
    await asyncio.to_thread(external_backup)
   await asyncio.sleep(3600)
 asyncio.create_task(loop())

@app.get('/api/trash')
def trash():
 with connect() as c: return [dict(r) for r in c.execute('SELECT id,name,month,qty FROM items WHERE deleted=1 ORDER BY id DESC')]
@app.post('/api/trash/{id}/restore')
def restore_item(id:int):
 with connect() as c:
  if not c.execute('UPDATE items SET deleted=0 WHERE id=? AND deleted=1',(id,)).rowcount: raise HTTPException(404,'Artikel nicht im Papierkorb')
 return {'ok':True}
@app.get('/api/backups')
def backups():
 folder=DATA/'backups'; folder.mkdir(exist_ok=True)
 return [{'name':p.name,'size':p.stat().st_size} for p in sorted(folder.glob('*.db'),reverse=True)]
@app.post('/api/backups')
def create_backup():
 from datetime import datetime
 folder=DATA/'backups'; folder.mkdir(exist_ok=True)
 target=folder/('manual-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.db')
 try: verified_backup(target)
 except Exception as e:
  print('Manual backup failed:',e,flush=True)
  raise HTTPException(500,'Sicherung fehlgeschlagen. Keine neue Sicherungsdatei erstellt.') from e
 return {'name':target.name}
@app.get('/api/backups/{name}')
def download_backup(name:str):
 if not re.fullmatch(r'[A-Za-z0-9_-]+\.db',name): raise HTTPException(400,'Ungültiger Dateiname')
 path=DATA/'backups'/name
 if not path.is_file(): raise HTTPException(404,'Backup nicht gefunden')
 with closing(sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro',uri=True)) as c:
  c.row_factory=sqlite3.Row; rows=[serializable_item(r) for r in c.execute('SELECT * FROM items ORDER BY id')]
 return Response(json.dumps(rows,ensure_ascii=False),media_type='application/json',headers={'Content-Disposition':f'attachment; filename={name}.json'})
@app.get('/api/qr')
def qr(address:str):
 from urllib.parse import urlparse
 u=urlparse(address)
 if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or len(address)>300: raise HTTPException(400,'Gültige HTTP(S)-Adresse eingeben')
 try:
  import qrcode
  img=qrcode.make(address); out=io.BytesIO(); img.save(out,format='PNG'); return Response(out.getvalue(),media_type='image/png')
 except ImportError: raise HTTPException(503,'QR-Bibliothek fehlt. LOOTVAULT aus dem vollständigen Update-Paket erneut installieren.')
class ScannerSource(BaseModel):
 address:str=Field(default='',max_length=300)

def scanner_address(address):
 from urllib.parse import urlsplit
 address=address.strip().rstrip('/')
 if not address: return ''
 try:
  u=urlsplit(address); port=u.port
  if u.scheme!='https' or not u.hostname or u.username or u.password or u.path or u.query or u.fragment or any(c.isspace() or c in '\\' for c in address): raise ValueError()
 except ValueError: raise HTTPException(400,'HTTPS-Serveradresse ohne Pfad eingeben (z. B. https://pc.example.ts.net)')
 return address

@app.get('/api/scanner-source')
def get_scanner_source():
 p=DATA/'scanner_source.json'
 try: return {'address':scanner_address(json.loads(p.read_text(encoding='utf-8'))['address'])}
 except (OSError,ValueError,KeyError,TypeError,HTTPException): return {'address':''}

@app.put('/api/scanner-source')
def set_scanner_source(body:ScannerSource):
 import tempfile
 address=scanner_address(body.address)
 with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=DATA,delete=False) as f:
  json.dump({'address':address},f); tmp=Path(f.name)
 try: os.replace(tmp,DATA/'scanner_source.json')
 finally: tmp.unlink(missing_ok=True)
 return {'address':address}

@app.get('/api/addresses')
def addresses():
 path=ROOT/'HANDY_ADRESSE.txt'
 return {'addresses':path.read_text(encoding='utf-8').splitlines() if path.exists() else []}


def load_creator():
 try:
  obj=json.loads((DATA/'creator_state.json').read_text(encoding='utf-8'))
  token,month=obj['token'],obj['month']
  if re.fullmatch(r'[A-Za-z0-9_-]{43}',token) and re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',month): return token,month
 except (OSError,ValueError,TypeError,KeyError): pass
 return '', ''
def save_creator(token,month):
 import tempfile
 with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=DATA,delete=False) as f:
  json.dump({'token':token,'month':month},f); tmp=Path(f.name)
 try: os.replace(tmp,DATA/'creator_state.json')
 finally: tmp.unlink(missing_ok=True)
creator=load_creator()
import threading
camera_lock=threading.Lock()
camera_frame=None
@app.get('/api/creator/status')
def creator_status():
 return {'token':creator[0],'month':creator[1]}
class CreatorStart(BaseModel):
 month:str=Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
@app.post('/api/creator/start')
def creator_start(body:CreatorStart):
 global creator,camera_frame
 with camera_lock:
  token=creator[0] or secrets.token_urlsafe(32)
  if creator!=(token,body.month):
   save_creator(token,body.month)
   creator=(token,body.month); camera_frame=None
 return {'token':token}
@app.post('/api/creator/stop')
def creator_stop():
 global creator,camera_frame
 with camera_lock:
  save_creator('','')
  creator=('', ''); camera_frame=None
 return {'ok':True}
def verify_overlay(token):
 expected,month=creator
 if not expected or not re.fullmatch(r'[A-Za-z0-9_-]{43}',token) or not hmac.compare_digest(token,expected): raise HTTPException(404,'Overlay deaktiviert')
 return month
@app.get('/api/creator/preview')
def creator_preview():
 return FileResponse(ROOT/'overlay.html')

@app.get('/overlay/{token}')
def overlay(token:str):
 verify_overlay(token)
 return FileResponse(ROOT/'overlay.html')
@app.get('/overlay/{token}/current')
def overlay_current(token:str):
 month=verify_overlay(token)
 with connect() as c:
  row=c.execute("SELECT id,name,price,qty,photo FROM items WHERE month=? AND deleted=0 AND status!='Wunschliste' ORDER BY id DESC LIMIT 1",(month,)).fetchone()
  total=c.execute("SELECT COALESCE(SUM(price*qty),0) FROM items WHERE month=? AND deleted=0 AND status!='Wunschliste'",(month,)).fetchone()[0]
 return {'item':{'id':row['id'],'name':row['name'],'price':row['price'],'photo':bool(row['photo']),'photo_key':hashlib.sha256((row['photo'] or '').encode()).hexdigest()[:20]} if row else None,'total':total,'month':month}
@app.get('/overlay/{token}/photo')
def overlay_photo(token:str):
 month=verify_overlay(token)
 with connect() as c:
  row=c.execute("SELECT id FROM items WHERE month=? AND deleted=0 AND status!='Wunschliste' ORDER BY id DESC LIMIT 1",(month,)).fetchone()
 if row is None: raise HTTPException(404)
 return item_photo(row['id'],True)

class CameraFrame(BaseModel):
 photo:str=Field(max_length=4000000)
@app.post('/api/creator/camera')
def publish_camera(body:CameraFrame):
 global camera_frame
 state=creator
 if not state[0]: raise HTTPException(409,'Zuerst Creator-Overlay aktivieren.')
 frame=None
 if body.photo:
  from PIL import Image
  try:
   with Image.open(io.BytesIO(image_bytes(body.photo))) as im:
    if im.width*im.height>16000000: raise ValueError('Foto zu groß')
    im.thumbnail((2000,2000)); out=io.BytesIO(); im.convert('RGB').save(out,format='JPEG',quality=87); frame=(secrets.token_hex(16),out.getvalue(),time.monotonic())
  except HTTPException: raise
  except Exception: raise HTTPException(400,'Ungültiges Foto')
 with camera_lock:
  if creator is not state: raise HTTPException(409,'Die OBS-Übertragung wurde geändert. Foto erneut senden.')
  camera_frame=frame
 return {'ok':True}
def active_camera(token):
 verify_overlay(token)
 with camera_lock:
  verify_overlay(token)
  frame=camera_frame
  return frame if frame and time.monotonic()-frame[2]<600 else None
@app.get('/overlay/{token}/camera')
def camera_overlay(token:str):
 verify_overlay(token)
 return HTMLResponse("""<!doctype html><html><meta charset=utf-8><style>html,body{margin:0;width:100%;height:100%;background:transparent}img{width:100%;height:100%;object-fit:contain}img[hidden]{display:none}</style><img id=photo hidden alt=''><script>let img=document.getElementById('photo'),last='',path=location.pathname;async function tick(){try{let r=await fetch(path+'/current',{cache:'no-store',signal:AbortSignal.timeout(4000)});if(!r.ok)throw Error();let x=await r.json();if(!x.key){img.hidden=true;img.removeAttribute('src');last=''}else if(x.key!==last){last=x.key;img.hidden=true;img.src=path+'/photo?v='+encodeURIComponent(last)}}catch(e){img.hidden=true;last=''}finally{setTimeout(tick,500)}}img.onload=()=>{img.hidden=false};img.onerror=()=>{img.hidden=true;last=''};tick();</script></html>""")
@app.get('/overlay/{token}/camera/current')
def camera_current(token:str):
 frame=active_camera(token)
 return {'key':frame[0] if frame else None}
@app.get('/overlay/{token}/camera/photo')
def camera_photo(token:str,v:str=''):
 frame=active_camera(token)
 if not frame or v!=frame[0]: raise HTTPException(404)
 return Response(frame[1],media_type='image/jpeg')

if __name__=='__main__':
 import uvicorn
 uvicorn.run(app,host=os.environ.get('LOOTVAULT_HOST','127.0.0.1'),port=8765,proxy_headers=True,forwarded_allow_ips='127.0.0.1')
