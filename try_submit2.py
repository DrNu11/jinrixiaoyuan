"""窗口内：提交尝试 + 验证码端点探测"""
import json, os, sys, time, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, SIGN, Cpdaily

c = Cpdaily()
assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login failed'

INST, WID, STU = '153019', '200514650', '11682285'
det = c.api(ATT + '/detailSignInstance', {'signWid': WID, 'signInstanceWid': INST})
dd = det['datas']
p = dd['signPlaceSelected'][4]   # 菏泽职业学院9号楼
print('围栏:', p['address'], p['longitude'], p['latitude'])

out = {}

print('\n=== [1] getUploadPolicy fileType=1 ===')
pol = c.api(ATT + '/getUploadPolicy', {'fileType': 1})
print(json.dumps(pol, ensure_ascii=False)[:800])
out['policy'] = pol

print('\n=== [2] submitSign 空 ticket + 无照片 ===')
body = {
    'signInstanceWid': INST, 'signWid': WID, 'stuSignWid': STU,
    'longitude': p['longitude'], 'latitude': p['latitude'],
    'position': p['address'], 'isMalposition': 0, 'abnormalReason': '',
    'signPhotoUrl': '', 'ticket': '', 'uaIsCpadaily': False,
    'isNeedExtra': 0, 'extraFieldItems': [],
    'deviceId': str(uuid.uuid4()), 'systemName': 'android',
    'systemVersion': '13', 'model': '23127PN0CC',
}
r2 = c.api(ATT + '/submitSign', body)
print(json.dumps(r2, ensure_ascii=False, indent=1))
out['submit_empty'] = r2

print('\n=== [3] PicCheck 验证码端点探测 ===')
for path in ['/captcha-open-api/v1/captcha/create/scenesImage']:
    try:
        r = c.s.post(c.base + path,
                     headers={'Content-Type': 'application/json;charset=utf-8',
                              'X-Requested-With': 'XMLHttpRequest'},
                     data=json.dumps({'accountKey': out['submit_empty'].get('datas'),
                                      'sceneCode': '62de32e3e26ac02f3d73f94b'}),
                     verify=False, timeout=15)
        print('%s -> HTTP %s  %s' % (path, r.status_code, r.text[:300]))
    except Exception as e:
        print('%s -> %s' % (path, e))

json.dump(out, open('window_step2.json', 'w'), ensure_ascii=False, indent=1)
print('\n已存 window_step2.json')
