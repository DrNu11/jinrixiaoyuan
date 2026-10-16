"""只记录 attendance / captcha 相关请求的完整头，写 cap_mitm.jsonl"""
import json, time
from mitmproxy import http
KEYS=('/student/attendance/','/captcha-open-api/','/stu/sign/')
F=open('cap_mitm.jsonl','a',encoding='utf-8')
def request(flow: http.HTTPFlow):
    u=flow.request.pretty_url
    if any(k in u for k in KEYS):
        rec={'t':time.strftime('%H:%M:%S'),'m':flow.request.method,
             'u':u.split('campusphere.net')[-1][:110],
             'h':dict(flow.request.headers),
             'd':(flow.request.get_text() or '')[:500]}
        F.write(json.dumps(rec,ensure_ascii=False)+'\n'); F.flush()
        print('[HIT] %s %s'%(rec['m'],rec['u']), flush=True)
def response(flow: http.HTTPFlow):
    u=flow.request.pretty_url
    if any(k in u for k in KEYS):
        try: b=flow.response.get_text()[:400]
        except Exception: b='<bin>'
        rec={'t':time.strftime('%H:%M:%S'),'RESP':u.split('campusphere.net')[-1][:110],'body':b}
        F.write(json.dumps(rec,ensure_ascii=False)+'\n'); F.flush()
        print('[RESP] %s -> %s'%(rec['RESP'], b[:160]), flush=True)
