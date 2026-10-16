"""版本门矩阵探测：UA/版本 × body 格式，找出能越过「版本过低」的组合"""
import base64, hashlib, json, os, sys, time, urllib.parse, uuid
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
from pyDes import des, CBC, PAD_PKCS5
from Crypto.Cipher import AES

T0 = time.time()
def log(m):
    print('[%.1fs] %s' % (time.time() - T0, m)); sys.stdout.flush()

DES_KEY, AES_KEY = 'XCE927==', 'abcdfe0987612345'

def des_enc(s, key=DES_KEY):
    k = des(key, CBC, b"\x01\x02\x03\x04\x05\x06\x07\x08", pad=None, padmode=PAD_PKCS5)
    return base64.b64encode(k.encrypt(s)).decode()

def aes_enc(data, key=AES_KEY):
    a = AES.new(key.encode(), AES.MODE_ECB)
    pad = AES.block_size - (len(data) % AES.block_size)
    return base64.b64encode(a.encrypt((data + chr(pad) * pad).encode())).decode()

def md5(s):
    return hashlib.md5(s.encode()).hexdigest()

c = Cpdaily()
assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login failed'
log('登录 OK')

d = (c.list_attendance().get('datas') or {})
uns = d.get('unSignedTasks') or []
if not uns:
    log('无未签任务'); sys.exit(0)
t = uns[0]
INST = t['signInstanceWid']
dd = c.api(ATT + '/detailSignInstance',
           {'signWid': t['signWid'], 'signInstanceWid': INST}).get('datas') or {}
p = (dd.get('signPlaceSelected') or [])[0]
lon, lat = str(p['longitude']), str(p['latitude'])
log('任务=%s 围栏=%s' % (t.get('taskName'), p.get('address')))

pol = c.api(ATT + '/getUploadPolicy', {'fileType': 1}).get('datas') or {}
photo_url = ''
if pol.get('formData') and pol.get('host'):
    form = dict(pol['formData'])
    with open('myphoto.jpg', 'rb') as f:
        r = requests.post(pol['host'], data=form,
                          files={'file': ('myphoto.jpg', f, 'image/jpeg')},
                          verify=False, timeout=30)
    if r.status_code in (200, 204):
        photo_url = pol['host'].rstrip('/') + '/' + form.get('key', '')
log('photo_url 就绪: %s' % bool(photo_url))

web_body = {'longitude': float(lon), 'latitude': float(lat), 'isMalposition': 0,
            'abnormalReason': '', 'signPhotoUrl': photo_url, 'position': p['address'],
            'ticket': '', 'uaIsCpadaily': True, 'signInstanceWid': INST}

HOST = c.base.split('//')[-1].split('/')[0]

def ua(ver):
    return ('Mozilla/5.0 (Linux; Android 14; 23127PN0CC Build/AP2A.240705.005; wv) '
            'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6099.230 '
            'Mobile Safari/537.36 okhttp/4.12.0 cpdaily/%s wisedu/%s' % (ver, ver))

results = []

# --- 格式 A：web 明文 JSON + extension/sign 头 ---
for ver in ['9.9.20', '9.10.0', '9.11.0', '9.12.0']:
    H = {'User-Agent': ua(ver), 'extension': '1', 'sign': '1',
         'CpdailyStandAlone': '0', 'Content-Type': 'application/json;charset=utf-8',
         'X-Requested-With': 'XMLHttpRequest', 'Host': HOST}
    r = c.s.post(ATT + '/submitSign', headers=H, data=json.dumps(web_body),
                 verify=False, timeout=20)
    log('A ver=%s -> %s' % (ver, r.text[:180]))
    results.append(('A', ver, r.text[:200]))

# --- 格式 B：core.py 加密体，版本号扫 ---
for ver in ['9.9.20', '9.10.0', '9.11.0', '9.12.0']:
    f = {'signInstanceWid': INST, 'signPhotoUrl': photo_url, 'longitude': lon,
         'latitude': lat, 'isMalposition': dd.get('isMalposition', 0),
         'abnormalReason': '', 'position': p['address'], 'uaIsCpadaily': True,
         'signVersion': '1.0.0'}
    ext = {"lon": lon, "model": "23127PN0CC", "appVersion": ver, "systemVersion": "14",
           "userId": "", "systemName": "android", "lat": lat, "deviceId": str(uuid.uuid1())}
    bs = aes_enc(json.dumps(f), AES_KEY)
    sf = dict(f); sf['bodyString'] = bs
    sd = {'version': 'first_v3', 'calVersion': 'firstv', 'bodyString': bs,
          'sign': md5(urllib.parse.urlencode(sf) + '&' + AES_KEY)}
    sd.update(ext)
    H = {'User-Agent': ua(ver), 'CpdailyStandAlone': '0', 'extension': '1',
         'Cpdaily-Extension': des_enc(json.dumps(ext), DES_KEY),
         'Content-Type': 'application/json; charset=utf-8',
         'Accept-Encoding': 'gzip', 'Host': HOST, 'Connection': 'Keep-Alive'}
    r = c.s.post(ATT + '/submitSign', headers=H, data=json.dumps(sd),
                 verify=False, timeout=20)
    log('B ver=%s -> %s' % (ver, r.text[:180]))
    results.append(('B', ver, r.text[:200]))
    time.sleep(0.5)

json.dump(results, open('ver_probe.json', 'w'), ensure_ascii=False, indent=1)
log('已存 ver_probe.json')
