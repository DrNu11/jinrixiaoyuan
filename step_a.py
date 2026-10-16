"""窗口内：登录 → 上传照片 → 取验证码挑战（下载图片）"""
import json, os, sys, time, uuid, requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily

INST, WID, STU = '153019', '200514650', '11682285'
AK = '62de2b14e26afe6487b2587e'
SC = '62de32e3e26ac02f3d73f94b'
TID = '1020481510696504'
UID = '20251260291'
DEV = str(uuid.uuid4())

c = Cpdaily()
assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login failed'
print('登录 OK')

# 1. 任务是否还在未签列表
lst = c.list_attendance()
uns = (lst.get('datas') or {}).get('unSignedTasks') or []
sgn = (lst.get('datas') or {}).get('signedTasks') or []
print('未签 %d / 已签 %d' % (len(uns), len(sgn)))
if sgn:
    print('!! 已有已签任务:', json.dumps(sgn, ensure_ascii=False)[:400])

det = c.api(ATT + '/detailSignInstance', {'signWid': WID, 'signInstanceWid': INST})
dd = det.get('datas') or {}
print('detail code=%s' % det.get('code'))
print('isPhoto=%s isFaceIdentify=%s isNeedExtra=%s' % (
    dd.get('isPhoto'), dd.get('isFaceIdentify'), dd.get('isNeedExtra')))
places = dd.get('signPlaceSelected') or []
print('围栏 %d 个' % len(places))
p = places[4] if len(places) > 4 else (places[0] if places else None)
print('选用围栏:', p and p.get('address'), p and p.get('longitude'), p and p.get('latitude'))

out = {'device': DEV, 'place': p}

# 2. 上传凭证
pol = c.api(ATT + '/getUploadPolicy', {'fileType': 1})
print('policy code=%s' % pol.get('code'))
out['policy'] = pol
pd = pol.get('datas') or {}
print('policy datas keys:', list(pd.keys()))

# 3. 传照片到 OSS
photo_url = ''
if pd.get('formData') and pd.get('host'):
    form = dict(pd['formData'])
    with open('myphoto.jpg', 'rb') as f:
        files = {'file': ('myphoto.jpg', f, 'image/jpeg')}
        r = requests.post(pd['host'], data=form, files=files, verify=False, timeout=30)
    print('OSS HTTP %s' % r.status_code)
    if r.status_code in (200, 204):
        photo_url = pd['host'].rstrip('/') + '/' + form.get('key', '')
        print('photo_url =', photo_url)
out['photo_url'] = photo_url

# 4. 新建验证码挑战
H = {'X-Requested-With': 'XMLHttpRequest', 'deviceId': DEV}
q = {'accountKey': AK, 'sceneCode': SC, 'tenantId': TID, 'userId': UID}
r = c.s.get(c.base + '/captcha-open-api/v1/captcha/create/scenesImage',
            params=q, headers=H, verify=False, timeout=20)
print('captcha HTTP %s' % r.status_code)
cap = r.json()
print(json.dumps(cap, ensure_ascii=False)[:300])
res = cap.get('result') or {}
out['scene'] = res.get('code')
out['scene_name'] = res.get('name')
out['images'] = res.get('imageInfos') or []
print('scene=%s 目标=%s 图片=%d' % (out['scene'], out['scene_name'], len(out['images'])))

codes = []
os.makedirs('piccheck2', exist_ok=True)
for i, im in enumerate(out['images']):
    path = im.get('path')
    ir = c.s.get(path, verify=False, timeout=20)
    open('piccheck2/%d.jpg' % i, 'wb').write(ir.content)
    codes.append({'i': i, 'code': im.get('code')})
json.dump(codes, open('piccheck2/codes.json', 'w'), ensure_ascii=False, indent=1)
print('已下载 %d 张图到 piccheck2/' % len(codes))

json.dump(out, open('window_step3.json', 'w'), ensure_ascii=False, indent=1)
print('已存 window_step3.json')
