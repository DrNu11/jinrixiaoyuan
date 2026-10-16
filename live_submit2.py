"""窗口内决定性实验 2：按 core.py 已验证的【加密提交格式】提交，ticket 留空。
SUCCESS → 卡点 C（识图）可整体绕过。
"""
import base64, hashlib, json, os, re, sys, time, urllib.parse, uuid
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
from pyDes import des, CBC, PAD_PKCS5
from Crypto.Cipher import AES

T0 = time.time()
def log(m):
    print('[%.1fs] %s' % (time.time() - T0, m)); sys.stdout.flush()

DES_KEY = 'XCE927=='
AES_KEY = 'abcdfe0987612345'
APP_UA = ('Mozilla/5.0 (Linux; Android 14; 23127PN0CC Build/AP2A.240705.005; wv) '
          'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6099.230 '
          'Mobile Safari/537.36 okhttp/4.12.0 cpdaily/9.9.20 wisedu/9.9.20')


def des_encrypt(s, key=DES_KEY):
    iv = b"\x01\x02\x03\x04\x05\x06\x07\x08"
    k = des(key, CBC, iv, pad=None, padmode=PAD_PKCS5)
    return base64.b64encode(k.encrypt(s)).decode()


def aes_encrypt(data, key=AES_KEY):
    aes = AES.new(key.encode(), AES.MODE_ECB)
    pad = AES.block_size - (len(data) % AES.block_size)
    data += chr(pad) * pad
    return base64.b64encode(aes.encrypt(data.encode())).decode()


def md5(s):
    return hashlib.md5(s.encode()).hexdigest()


c = Cpdaily()
assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login failed'
log('登录 OK')

lst = c.list_attendance()
d = lst.get('datas') or {}
uns = d.get('unSignedTasks') or []
if not uns:
    log('无未签任务'); sys.exit(0)
t = uns[0]
INST, WID = t['signInstanceWid'], t['signWid']
det = c.api(ATT + '/detailSignInstance', {'signWid': WID, 'signInstanceWid': INST})
dd = det.get('datas') or {}
places = dd.get('signPlaceSelected') or []
p = places[0]
log('任务=%s 围栏=%s' % (t.get('taskName'), p.get('address')))

# 上传照片
photo_url = ''
pol = c.api(ATT + '/getUploadPolicy', {'fileType': 1})
pd = pol.get('datas') or {}
if pd.get('formData') and pd.get('host'):
    form = dict(pd['formData'])
    with open('myphoto.jpg', 'rb') as f:
        r = requests.post(pd['host'], data=form,
                          files={'file': ('myphoto.jpg', f, 'image/jpeg')},
                          verify=False, timeout=30)
    if r.status_code in (200, 204):
        photo_url = pd['host'].rstrip('/') + '/' + form.get('key', '')
    log('OSS %s photo_url=%s' % (r.status_code, photo_url[:80]))

lon = str(p['longitude']); lat = str(p['latitude'])

# 表单（严格照 core.py）
f = {'signInstanceWid': INST}
f['signPhotoUrl'] = photo_url
f['longitude'] = lon
f['latitude'] = lat
f['isMalposition'] = dd.get('isMalposition', 0)
f['abnormalReason'] = ''
f['position'] = p['address']
f['uaIsCpadaily'] = True
f['signVersion'] = '1.0.0'

extension = {"lon": lon, "model": "23127PN0CC", "appVersion": "9.9.20",
             "systemVersion": "14", "userId": "", "systemName": "android",
             "lat": lat, "deviceId": str(uuid.uuid1())}

body_string = aes_encrypt(json.dumps(f), AES_KEY)
sign_form = dict(f); sign_form['bodyString'] = body_string
submit_data = {
    'version': 'first_v3', 'calVersion': 'firstv', 'bodyString': body_string,
    'sign': md5(urllib.parse.urlencode(sign_form) + '&' + AES_KEY),
}
submit_data.update(extension)

H = {
    'User-Agent': APP_UA, 'CpdailyStandAlone': '0', 'extension': '1',
    'Cpdaily-Extension': des_encrypt(json.dumps(extension), DES_KEY),
    'Content-Type': 'application/json; charset=utf-8',
    'Accept-Encoding': 'gzip',
    'Host': c.base.split('//')[-1].split('/')[0],
    'Connection': 'Keep-Alive',
}
r = c.s.post(ATT + '/submitSign', headers=H, data=json.dumps(submit_data),
             verify=False, timeout=20)
log('submitSign HTTP %s' % r.status_code)
log('响应: %s' % r.text[:600])
json.dump({'submit': r.text[:2000], 'photo_url': photo_url, 'form': f},
          open('live_submit2.json', 'w'), ensure_ascii=False, indent=1)
log('已存 live_submit2.json')
