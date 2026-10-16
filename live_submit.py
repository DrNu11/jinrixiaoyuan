"""窗口内决定性实验：用【前端原始 body 形状】+ 空 ticket 直接 submitSign。
若 SUCCESS → 卡点 C（识图）可整体绕过。
"""
import json, os, sys, time, uuid, requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily

T0 = time.time()
def log(m):
    print('[%.1fs] %s' % (time.time() - T0, m)); sys.stdout.flush()

c = Cpdaily()
assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login failed'
log('登录 OK')

lst = c.list_attendance()
d = lst.get('datas') or {}
uns = d.get('unSignedTasks') or []
log('未签 %d / 已签 %d' % (len(uns), len(d.get('signedTasks') or [])))
if not uns:
    log('无未签任务，退出'); sys.exit(0)

t = uns[0]
INST, WID = t['signInstanceWid'], t['signWid']
det = c.api(ATT + '/detailSignInstance', {'signWid': WID, 'signInstanceWid': INST})
dd = det.get('datas') or {}
log('任务=%s isPhoto=%s isFaceIdentify=%s isNeedExtra=%s' % (
    t.get('taskName'), dd.get('isPhoto'), dd.get('isFaceIdentify'), dd.get('isNeedExtra')))
log('qrUuid=%r' % dd.get('qrUuid'))

places = dd.get('signPlaceSelected') or []
p = places[0] if places else None
log('围栏 %d 个，选用: %s' % (len(places), p and p.get('address')))

# 1. 上传照片
photo_url = ''
pol = c.api(ATT + '/getUploadPolicy', {'fileType': 1})
pd = pol.get('datas') or {}
if pd.get('formData') and pd.get('host'):
    form = dict(pd['formData'])
    with open('myphoto.jpg', 'rb') as f:
        r = requests.post(pd['host'], data=form,
                          files={'file': ('myphoto.jpg', f, 'image/jpeg')},
                          verify=False, timeout=30)
    log('OSS HTTP %s' % r.status_code)
    if r.status_code in (200, 204):
        photo_url = pd['host'].rstrip('/') + '/' + form.get('key', '')
        log('photo_url=%s' % photo_url[:90])
else:
    log('policy 无 formData: %s' % json.dumps(pol, ensure_ascii=False)[:200])

# 2. checkValidation
dev = str(uuid.uuid4())
cv = c.api(ATT + '/checkValidation', {'deviceId': dev, 'qrUuid': dd.get('qrUuid') or ''})
log('checkValidation -> %s' % json.dumps(cv, ensure_ascii=False)[:300])

# 3. 决定性提交：前端原始 body 形状，ticket=""
body = {
    'longitude': float(p['longitude']), 'latitude': float(p['latitude']),
    'isMalposition': 0, 'abnormalReason': '',
    'signPhotoUrl': photo_url, 'position': p['address'],
    'ticket': '', 'uaIsCpadaily': True,
    'signInstanceWid': INST,
}
H = dict(c.s.headers)
H.update({'extension': '1', 'sign': '1',
          'Content-Type': 'application/json;charset=utf-8',
          'X-Requested-With': 'XMLHttpRequest'})
r = c.s.post(ATT + '/submitSign', headers=H, data=json.dumps(body),
             verify=False, timeout=20)
log('submitSign HTTP %s' % r.status_code)
log('响应: %s' % r.text[:600])

json.dump({'task': t, 'detail_keys': list(dd.keys()), 'photo_url': photo_url,
           'checkValidation': cv, 'submit': r.text[:2000]},
          open('live_submit.json', 'w'), ensure_ascii=False, indent=1)
log('已存 live_submit.json')
