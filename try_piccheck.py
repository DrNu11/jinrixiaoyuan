"""直连 PicCheck 验证码接口"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import Cpdaily

c = Cpdaily()
assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login failed'

AK = '62de2b14e26afe6487b2587e'
SC = '62de32e3e26ac02f3d73f94b'
TID = '1020481510696504'
UID = '20251260291'

H = {'Content-Type': 'application/json;charset=utf-8',
     'X-Requested-With': 'XMLHttpRequest'}
B = c.base + '/captcha-open-api/v1/captcha'

shapes = [
    {'accountKey': AK, 'sceneCode': SC},
    {'accountKey': AK, 'sceneCode': SC, 'tenantId': TID, 'userId': UID},
    {'accountKey': AK, 'sceneCode': SC, 'tenantId': TID, 'userId': UID, 'type': 'scene'},
]

for i, s in enumerate(shapes):
    try:
        r = c.s.post(B + '/create/scenesImage', headers=H, data=json.dumps(s),
                     verify=False, timeout=20)
        txt = r.text
        print('--- shape %d ---' % i)
        print(json.dumps(s, ensure_ascii=False))
        print('HTTP %s  len=%d' % (r.status_code, len(txt)))
        print(txt[:900])
        if r.status_code == 200 and len(txt) > 100:
            open('piccheck_%d.json' % i, 'w').write(txt)
            print('>> 已存 piccheck_%d.json' % i)
        print()
    except Exception as e:
        print('shape %d -> %s' % (i, e))
