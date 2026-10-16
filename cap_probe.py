import json, os, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import Cpdaily

AK='62de2b14e26afe6487b2587e'; SC='62de32e3e26ac02f3d73f94b'
TID='1020481510696504'; UID='20251260291'

c=Cpdaily(); assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']),'login fail'
dev=str(uuid.uuid4())
H={'X-Requested-With':'XMLHttpRequest','deviceId':dev}
base={'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':UID}
r=c.s.post(c.base+'/captcha-open-api/v1/captcha/create/scenesImage',
           headers=H, files=[(k,(None,v)) for k,v in base.items()], verify=False, timeout=20)
j=r.json()
print('=== FULL create response (keys) ===')
print(json.dumps(j, ensure_ascii=False)[:1500])
res=j.get('result') or {}
print('\nresult keys:', list(res.keys()))
print('name =', res.get('name'))
print('correctImageCodes present?', 'correctImageCodes' in res, res.get('correctImageCodes'))
imgs=res.get('imageInfos') or []
if imgs:
    p=imgs[0]['path']
    print('\nimage[0] path =', p)
    print('\n=== URL variants ===')
    variants = [
        p,
        p.replace('/pretreatment/','/source/'),
        p.replace('/pretreatment/','/original/'),
        p.replace('/pretreatment/','/raw/'),
        p.replace('/pretreatment/','/image/'),
        p.replace('/pretreatment/','/'),
        p.replace('/pretreatment/','/thumbnail/'),
        p.replace('/pretreatment/','/preview/'),
        p.replace('pretreatment','origin'),
        p.replace('pretreatment','clean'),
        p.replace('pretreatment','source'),
    ]
    for v in variants:
        try:
            ir=c.s.get(v, verify=False, timeout=15)
            print('%s -> HTTP %s len=%s %s' % ('OK ' if ir.status_code==200 else 'ERR',
                  ir.status_code, len(ir.content), v[:130]))
        except Exception as e:
            print('EXC', str(e)[:60], v[:100])
