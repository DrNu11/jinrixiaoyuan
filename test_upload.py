import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import requests
requests.packages.urllib3.disable_warnings()
from cpdaily import ATT, Cpdaily
from auto_sign import upload_photo
from PIL import Image

ph=sys.argv[1]; user=sys.argv[2]; pw=sys.argv[3]
im=Image.open(ph); print('照片: %s  %s  %dx%d  %.1fKB'%(ph,im.mode,im.width,im.height,os.path.getsize(ph)/1024))
c=Cpdaily(); assert c.login(user,pw),'登录失败'
url=upload_photo(c, ph)
print('上传结果:', url[:150] if url else '(空)')
if url:
    print('长度:', len(url))
    try:
        r=requests.get(url,verify=False,timeout=20)
        print('回读: HTTP %s  %s  %d bytes'%(r.status_code, r.headers.get('content-type'), len(r.content)))
    except Exception as e: print('回读失败:', str(e)[:80])
