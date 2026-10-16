"""用选中的图块下标提交 validate（读 cap/meta.json）"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import Cpdaily

AK = '62de2b14e26afe6487b2587e'
SC = '62de32e3e26ac02f3d73f94b'
TID = '1020481510696504'
UID = '20251260291'


def main():
    idx = [int(x) for x in sys.argv[1:]]
    meta = json.load(open('cap/meta.json'))
    c = Cpdaily()
    assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login failed'
    base = {'accountKey': AK, 'sceneCode': SC, 'tenantId': TID, 'userId': UID}
    H = {'X-Requested-With': 'XMLHttpRequest', 'deviceId': meta['device']}
    f = [(k, (None, v)) for k, v in base.items()]
    f.append(('scenesImageCode', (None, meta['scene'])))
    for i in idx:
        f.append(('scenesImageCodes', (None, meta['codes'][i])))
    r = c.s.post(c.base + '/captcha-open-api/v1/captcha/validate/scenesImage',
                 headers=H, files=f, verify=False, timeout=20)
    print('目标 =', meta['name'], '| 选中', idx)
    print(r.text[:400])


if __name__ == '__main__':
    main()
