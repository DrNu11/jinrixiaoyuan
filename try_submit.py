"""窗口内提交尝试 —— checkValidation → (可选) 照片上传 → submitSign"""
import json, os, sys, time, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, SIGN, Cpdaily

user, pwd = os.environ['CPD_USER'], os.environ['CPD_PASS']
INST, STU = '153019', '11682285'

c = Cpdaily()
assert c.login(user, pwd), 'login failed'
print('登录 OK')

# 真实格式的设备 UUID（不是空串）
dev_uuid = str(uuid.uuid4())
print('deviceId =', dev_uuid)

print('\n=== [1] checkValidation（真实 UUID）===')
r1 = c.api(ATT + '/checkValidation', {'deviceId': dev_uuid, 'qrUuid': ''})
print(json.dumps(r1, ensure_ascii=False, indent=1))

print('\n=== [2] getUploadPolicy ===')
pol = c.api(ATT + '/getUploadPolicy', {})
print(json.dumps(pol, ensure_ascii=False, indent=1)[:1500])

json.dump({'validation': r1, 'policy': pol}, open('window_step.json', 'w'),
          ensure_ascii=False, indent=1)
print('\n已存 window_step.json')
