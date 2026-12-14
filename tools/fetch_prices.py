# מוריד את מחירי היום של הסניפים שלנו מאתר שקיפות המחירים (publishedprices) ושומר קובץ מצומצם לסל חכם
import requests, re, gzip, io, json, sys, os, zipfile, datetime, urllib3
import xml.etree.ElementTree as ET
urllib3.disable_warnings()
BASE = 'https://url.publishedprices.co.il'
CHAINS = [  # מפתח, משתמש, שם, מילת חיפוש לסניף
  ('rl', 'RamiLevi', 'רמי לוי', 'תלפיות'),
  ('oa', 'osherad', 'אושר עד', 'תלפיות'),
]
def unpack(b):
    if b[:2] == b'\x1f\x8b': return gzip.decompress(b)
    if b[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(b)); return z.read(z.namelist()[0])
    return b
def text_of(b):
    for enc in ('utf-8-sig', 'utf-16', 'windows-1255'):
        try: return b.decode(enc)
        except Exception: pass
    return b.decode('utf-8', 'ignore')
def session(user):
    import time
    for i in range(5):
        try: return _session(user)
        except Exception as e:
            print('  retry', i, repr(e)[:120]); time.sleep(20)
    return _session(user)
def _session(user):
    s = requests.Session(); s.verify = False; s.headers['User-Agent'] = 'Mozilla/5.0'
    r = s.get(BASE + '/login', timeout=40)
    tok = re.search(r'name="csrftoken"\s+content="([^"]+)"', r.text)
    r = s.post(BASE + '/login/user', data={'username': user, 'password': '', 'csrftoken': tok.group(1) if tok else '', 'r': ''}, timeout=40)
    r = s.get(BASE + '/file', timeout=40)
    tok = re.search(r'name="csrftoken"\s+content="([^"]+)"', r.text)
    s.tok = tok.group(1) if tok else ''
    return s
def listing(s, search):
    d = {'sEcho': 1, 'iColumns': 5, 'sColumns': ',,,,', 'iDisplayStart': 0, 'iDisplayLength': 100000, 'sSearch': search, 'bRegex': 'false', 'iSortingCols': 0, 'cd': '/', 'csrftoken': s.tok}
    for i, n in enumerate(['fname', 'typeLabel', 'size', 'ftime', '']): d['mDataProp_%d' % i] = n
    r = s.post(BASE + '/file/json/dir', data=d, timeout=60)
    try: return [x.get('fname') or x.get('name') for x in r.json().get('aaData', [])]
    except Exception:
        print('  listing failed', r.status_code, r.text[:200]); return []
def get(s, name):
    r = s.get(BASE + '/file/d/' + name, timeout=180); r.raise_for_status(); return text_of(unpack(r.content))
def tag(e, *names):
    for n in names:
        for c in e.iter():
            if c.tag.lower() == n.lower() and c.text: return c.text.strip()
    return ''
out = {'updated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'stores': {}, 'items': {}}
for key, user, cname, word in CHAINS:
    try:
        s = session(user)
        files = [f for f in listing(s, '') if f]
        print(cname, 'files:', len(files), files[:3])
        st = sorted([f for f in files if re.match(r'(?i)stores', f)])
        store_id, store_name = None, ''
        if st:
            root = ET.fromstring(get(s, st[-1]).encode('utf-8'))
            cands = []
            for e in root.iter():
                if e.tag.lower() in ('store', 'branch'):
                    nm = tag(e, 'StoreName'); ad = tag(e, 'Address'); ct = tag(e, 'City'); sid = tag(e, 'StoreId', 'StoreID')
                    if word in nm or word in ad: cands.append((sid, nm, ad, ct))
            print('  candidates:', cands)
            jr = [c for c in cands if 'ירושלים' in (c[1] + c[2] + c[3]) or c[3] in ('3000',)] or cands
            if jr: store_id, store_name = jr[0][0], jr[0][1]
        if not store_id: print('  no store found'); continue
        sid3 = store_id.zfill(3)
        def isp(f):
            if not re.match(r'(?i)pricefull', f): return False
            parts = re.sub(r'\.\w+$', '', f).split('-')[1:]   # [תת-רשת, סניף, תאריך, שעה] או [סניף, תאריך-שעה]
            st_part = parts[1] if len(parts) >= 4 else parts[0] if parts else ''
            return st_part.isdigit() and int(st_part) == int(store_id)
        pf = sorted([f for f in files if isp(f)])
        if not pf: pf = sorted([f for f in listing(s, 'PriceFull') if f and isp(f)]); print('  via search:', len(pf))
        if not pf:
            allp = [f for f in listing(s, 'Price') if f]; print('  price-like files:', len(allp), allp[:5]); continue
        day = lambda f: (re.findall(r'(20\d{6})', f) or [''])[-1]
        last = max(day(f) for f in pf); pf = [f for f in pf if day(f) == last]
        print('  store', store_id, store_name, 'pricefull files:', pf)
        n = 0
        its = []
        for f in pf: its += [e for e in ET.fromstring(get(s, f).encode('utf-8')).iter() if e.tag.lower() == 'item']
        for it in its:
            bc = tag(it, 'ItemCode'); nm = max([tag(it, 'ItemName', 'ItemNm'), tag(it, 'ManufacturerItemDescription')], key=len); pr = tag(it, 'ItemPrice')
            if not bc or not pr: continue
            try: p = round(float(pr), 2)
            except Exception: continue
            rec = out['items'].setdefault(bc, {'n': nm})
            if not rec.get('n'): rec['n'] = nm
            rec[key] = p
            w = tag(it, 'bIsWeighted')
            if w == '1': rec['w'] = 1
            n += 1
        out['stores'][key] = {'chain': cname, 'name': store_name, 'id': store_id, 'file': pf[-1], 'count': n}
        # מבצעים של הסניף (PromoFull) – רק מבצעים פתוחים לכולם, עם תאריכים
        def isprom(f):
            if not re.match(r'(?i)promofull', f): return False
            parts = re.sub(r'\.\w+$', '', f).split('-')[1:]
            st_part = parts[1] if len(parts) >= 4 else parts[0] if parts else ''
            return st_part.isdigit() and int(st_part) == int(store_id)
        prf = sorted([f for f in files if isprom(f)])
        if prf:
            lastd = max(day(f) for f in prf); prf = [f for f in prf if day(f) == lastd]
            print('  promo files:', prf)
            np = 0; dbg = {}
            for f in prf:
                root_p = ET.fromstring(get(s, f).encode('utf-8'))
                allp = [e for e in root_p.iter() if e.tag.lower() == 'promotion']
                print('  promotions in file:', len(allp))
                if allp: print('  sample:', ET.tostring(allp[0], encoding='unicode')[:1500].replace('\n', ' '))
                for pr in allp:
                    dbg[tag(pr, 'ClubId')] = dbg.get(tag(pr, 'ClubId'), 0) + 1
                    club = tag(pr, 'ClubId')
                    if club and club.strip() not in ('0', '00', '0 - כלל הלקוחות') and 'כלל' not in club: continue
                    if tag(pr, 'AdditionalIsCoupon') == '1': dbg['coupon'] = dbg.get('coupon', 0) + 1; continue
                    raw = [tag(i, 'ItemCode') for i in pr.iter() if i.tag.lower() == 'item']
                    items = [x for x in raw if x and x in out['items']]
                    if not raw: dbg['noitems'] = dbg.get('noitems', 0) + 1
                    elif not items: dbg['notinstore'] = dbg.get('notinstore', 0) + 1
                    if not items or len(items) > 400: continue
                    desc = tag(pr, 'PromotionDescription')
                    sd = tag(pr, 'PromotionStartDate')[:10]; ed = tag(pr, 'PromotionEndDate')[:10]
                    mq = tag(pr, 'MinQty'); dp = tag(pr, 'DiscountedPrice')
                    try: mq = float(mq) if mq else None
                    except Exception: mq = None
                    try: dp = round(float(dp), 2) if dp else None
                    except Exception: dp = None
                    out.setdefault('promos', []).append([key, desc, sd, ed, mq, dp, items]); np += 1
            print('  promos:', np, 'clubs:', dbg)
        print('  items:', n)
    except Exception as e:
        print(cname, 'ERROR', repr(e))
if not out['items']: print('no items – keeping old file'); sys.exit(0)
os.makedirs('prices', exist_ok=True)
# פורמט מצומצם: [ברקוד, שם, מחיר רמי לוי, מחיר אושר עד, שקיל]
rows = [[bc, r['n'], r.get('rl'), r.get('oa'), r.get('w', 0)] for bc, r in out['items'].items()]
json.dump({'updated': out['updated'], 'stores': out['stores'], 'cols': ['bc', 'name', 'rl', 'oa', 'w'], 'rows': rows, 'promos': out.get('promos', [])}, open('prices/prices.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('saved', len(rows), 'products')
