"""Best-effort keyless search. Search snippets are untrusted and may be stale."""
import re
from pathlib import Path
VERSION = (Path(__file__).parent / 'VERSION.txt').read_text(encoding='utf-8-sig').strip()
import json, logging, urllib.request, urllib.error
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from decimal import Decimal, InvalidOperation

GENERIC={'funko','pop','marvel','figur','figure','merchandise','sammlerartikel','collectible','collectibles'}
CATEGORIES=[('Schlüsselanhänger',r'\b(schlüsselanhänger|keychain|keyring)\b'),('Plüschtier',r'\b(plüsch\w*|plush|kuscheltier)\b'),('Kleidung',r'\b(t-shirt|tshirt|hoodie|sweatshirt|shirt|socken|socks)\b'),('Tasse',r'\b(tasse|mug|becher)\b'),('Poster',r'\bposter\b'),('Figur',r'\b(figur\w*|figure|funko pop|statue)\b')]
FRANCHISES=['Marvel','Pokémon','Pokemon','Star Wars','Harry Potter','Fallout','The Witcher','Dragon Ball','One Piece','Naruto','Minecraft','Demon Slayer','Attack on Titan','Lord of the Rings','Herr der Ringe','DC Comics','Disney','Sonic','Super Mario','Zelda','Warhammer','Fortnite','Overwatch']
STOP=set('der die das ein eine und mit von für the a an and with merchandise kaufen shop preis price artikel online figur figure sammlerartikel'.split())
PRICE=re.compile(r'(?<![\w\d.,])(?:€\s*|EUR\s+)(\d{1,5}(?:[.,]\d{2})?)(?![\d.,])|(?<![\w\d.,])(\d{1,5}(?:[.,]\d{2})?)\s*(?:€|EUR\b)',re.I)
BAD_PRICE=re.compile(r'\b(?:ab|bis|versand|shipping|delivery|porto|rabatt|ersparnis|save|from|starting|statt|uvp|rrp|monatlich|rate|bundle|setpreis|je monat)\b',re.I)

def tokens(value):
 return {x for x in re.findall(r'[^\W_]+',value.casefold()) if x not in STOP and len(x)>1}

def search_rows(query):
 from ddgs import DDGS
 return DDGS(timeout=12).text(query,region='de-de',safesearch='moderate',max_results=8,backend='auto')

LOG=logging.getLogger('lootvault.research')

def provider_rows(query, backend):
 from ddgs import DDGS
 with DDGS(timeout=10) as client:
  return client.text(query,region='de-de',safesearch='moderate',max_results=6,backend=backend)

def upc_rows(code):
 req=urllib.request.Request('https://api.upcitemdb.com/prod/trial/lookup?'+urlencode({'upc':code}),headers={'Accept':'application/json','User-Agent':f'LootVault/{VERSION}'})
 try:
  with urllib.request.urlopen(req,timeout=10) as response: data=json.loads(response.read(2_000_000))
 except urllib.error.HTTPError as e:
  if e.code==404: return []
  raise
 rows=[]
 for item in data.get('items',[])[:8]:
  if not any(str(item.get(k,'')).lstrip('0')==code.lstrip('0') for k in ('ean','upc','gtin') if item.get(k)): continue
  title=str(item.get('title') or '').strip()
  if not title: continue
  info=' | '.join(str(item.get(k) or '') for k in ('brand','category','description'))[:550]
  rows.append({'title':title,'body':f'EAN {code} | {info}','href':'https://www.upcitemdb.com/upc/'+code,'provider':'UPCitemdb','no_price':True})
  for offer in item.get('offers',[])[:5]:
   if str(offer.get('currency','')).upper()!='EUR': continue
   if not isinstance(offer.get('price'),(int,float)) or not 0<offer['price']<=9999: continue
   ot=str(offer.get('title') or '').strip()
   if not ot or not tokens(title)<=tokens(ot): continue
   rows.append({'title':ot,'body':f'EAN {code} | Angebot: {offer["price"]:.2f} EUR','href':str(offer.get('link') or ''),'provider':'UPCitemdb'})
 return rows

def collect_rows(query, barcode):
 jobs=[('DuckDuckGo',lambda:provider_rows(query,'duckduckgo')),('Brave',lambda:provider_rows(query,'brave')),('Yahoo',lambda:provider_rows(query,'yahoo'))]
 if barcode: jobs.insert(0,('UPCitemdb',lambda:upc_rows(barcode)))
 raw=[]; diagnostics=[]
 with ThreadPoolExecutor(max_workers=4) as pool:
  futures=[(label,pool.submit(fn)) for label,fn in jobs]
  for label,future in futures:
   try:
    rows=future.result() or []
    raw.extend(dict(r,provider=r.get('provider',label)) for r in rows if isinstance(r,dict))
    diagnostics.append(label+': '+str(len(rows))+' Treffer')
   except Exception as e:
    status='HTTP '+str(e.code) if isinstance(e,urllib.error.HTTPError) else type(e).__name__
    LOG.warning('%s: %s: %s',label,status,str(e)[:250])
    diagnostics.append(label+': '+status)
 return raw, diagnostics

def price_from(text):
 found=[]
 for m in PRICE.finditer(text):
  # Refuse shipping, ranges, discounts and other qualified amounts near the price.
  vicinity=text[max(0,m.start()-22):min(len(text),m.end()+22)]
  if BAD_PRICE.search(vicinity) or re.search(r'\d\s*[-–—]\s*\d',vicinity): continue
  try: amount=Decimal((m.group(1) or m.group(2)).replace(',','.'))
  except InvalidOperation: continue
  if Decimal('0')<amount<=Decimal('9999'): found.append(amount)
 if len(set(found))!=1: return None
 # If several distinct explicit amounts exist, do not choose one automatically.
 all_amounts={Decimal((m.group(1) or m.group(2)).replace(',','.')) for m in PRICE.finditer(text)}
 return float(found[0]) if len(all_amounts)==1 else None

def research(name='',franchise='',barcode=''):
 name=name.strip()[:300]; franchise=franchise.strip()[:120]; barcode=barcode.strip()
 if not re.fullmatch(r'\d{8,14}',barcode): barcode=''
 query=barcode or ' '.join(x for x in (name,franchise if franchise.casefold() not in name.casefold() else '', 'Preis') if x)
 if not (name or franchise or barcode): return {'query':'','results':[],'warning':'Bitte Artikelname oder EAN eingeben.'}
 raw,diagnostics=collect_rows(query,barcode)
 if barcode and name and not any(isinstance(r,dict) and r.get('title') and r.get('href') and re.search(r'(?<!\d)'+barcode+r'(?!\d)',str(r.get('title',''))+' '+str(r.get('body',''))) for r in raw):
  fallback=' '.join(x for x in (name,franchise if franchise.casefold() not in name.casefold() else '', 'Preis') if x)
  extra,more=collect_rows(fallback,''); raw+=extra; diagnostics+=['Namenssuche '+x for x in more]; query+=' / '+fallback
 results=[]; seen=set(); nt=tokens(name)
 for r in raw or []:
  if not isinstance(r,dict): continue
  title=str(r.get('title') or '')[:350]; snippet=str(r.get('body') or '')[:700]; url=str(r.get('href') or '')[:2000]
  try: u=urlsplit(url)
  except ValueError: continue
  if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or url in seen or not title: continue
  alltext=title+' '+snippet; tt=tokens(title); at=tokens(alltext)
  exact=bool(barcode and re.search(r'(?<!\d)'+barcode+r'(?!\d)',alltext))
  # For name-only suggestions require all distinctive words in the title, not just a generic franchise.
  matched=exact or (len(nt)>=2 and bool(nt-GENERIC) and nt<=tt and (not franchise or tokens(franchise)<=at))
  # Different figure numbers or versions must not be used for automatic prices.
  if not exact and any(t.isdigit() and t not in tt for t in nt): matched=False
  category=next((c for c,p in CATEGORIES if re.search(p,title,re.I)), '') if matched else ''
  franchise_hit=next((f for f in FRANCHISES if re.search(r'(?<!\w)'+re.escape(f)+r'(?!\w)',title,re.I)), '') if matched else ''
  seen.add(url)
  results.append({'category':category,'franchise':franchise_hit,'title':title,'snippet':snippet,'url':url,'domain':u.hostname,'match':matched,'exact_ean':exact,'price':price_from(alltext) if matched and not r.get('no_price') else None,'provider':r.get('provider','Web')})
 results.sort(key=lambda r:(r['exact_ean'],r['match']),reverse=True)
 exacts=[r for r in results if r['exact_ean']]
 # Require shared distinctive title words for automatic EAN suggestions.
 generic=GENERIC|set('dc comics led 11 cm 11cm figurine figurine statuette figura figurka figurine figurine leuchtfigur figurka sammlen sammeln superheld superhelden superhero collectible collection toys toy ca neu new kaufen online angebot dccomics'.split())
 def distinctive(r): return {x for x in tokens(r['title'])-generic if not x.isdigit()}
 conflict=any(not (distinctive(a)&distinctive(b)) or ({'flash','superman','batman','wonder','joker'}&distinctive(a)) != ({'flash','superman','batman','wonder','joker'}&distinctive(b)) and bool({'flash','superman','batman','wonder','joker'}&distinctive(a)) and bool({'flash','superman','batman','wonder','joker'}&distinctive(b)) for i,a in enumerate(exacts) for b in exacts[i+1:])
 # EAN alone is insufficient if the user supplied a conflicting product title.
 name_conflict=bool(nt-GENERIC) and len(nt)>=2 and bool(exacts) and not any((nt-GENERIC)<=tokens(r['title']) for r in exacts)
 conflict=conflict or name_conflict
 prices=[r for r in results if r['match'] and r['price'] is not None and (not barcode or r['exact_ean'])]
 proposal=None
 if prices and not conflict:
  vals=[r['price'] for r in prices]
  if max(vals)<=min(vals)*1.25: proposal=min(prices,key=lambda r:r['price'])
 warning='Widersprüchliche EAN-Titel. Bitte Produkt und Preis selbst auswählen.' if conflict else ('' if results else 'Keine verwertbaren Online-Treffer. Details je Anbieter unten. Externe Suche bleibt verfügbar.')
 return {'query':query,'results':results,'price_suggestion':proposal,'product_suggestion':exacts[0] if exacts and not conflict else None,'conflict':conflict,'diagnostics':diagnostics,'warning':warning}
